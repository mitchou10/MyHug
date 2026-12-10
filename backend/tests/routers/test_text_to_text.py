"""Text to text: a person writes the text a row should give, or corrects the one a model proposed."""

import csv
import io
import json

from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from tests.routers.test_annotations import DATASET, TASKS, answer_url
from tests.routers.test_annotations import ready as ready  # ada's texts: 5 in train, 2 in test
from tests.routers.test_dataset_files import work as work
from tests.routers.test_datasets import share
from tests.routers.test_preannotators import register, url

__all__ = ["ready", "work"]

HOW = "Say it in French"


async def make(client, **changes) -> dict:
    body = {"name": "translate", "type": "text_to_text", "text_column": "text", "instruction": HOW}
    response = await client.post(TASKS, json={**body, **changes})
    assert response.status_code == 201, response.text
    return response.json()


async def write(client, task: dict, *texts: str, row: int = 0, **body):
    return await client.put(answer_url(task, row=row), json={"captions": list(texts), **body})


async def test_the_task_has_an_instruction_a_reference_and_a_number_of_answers(client, ready) -> None:
    task = await make(client, reference_column="label", max_answers=3)
    assert (task["type"], task["labels"]) == ("text_to_text", [])
    assert task["config"] == {"text_column": "text", "reference_column": "label", "instruction": HOW, "max_answers": 3}
    plain = await make(client, name="plain", instruction=None)
    assert plain["config"] == {"text_column": "text", "reference_column": None, "instruction": "", "max_answers": 1}
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert (rows[0]["text"], rows[0]["reference"]) == ("great", "pos")  # the source, and the reference next to it
    assert (await client.get(f"/api/tasks/{plain['id']}/rows")).json()["rows"][0]["reference"] is None
    for changes, why in (
        ({"text_column": "nope"}, "source column"),
        ({"reference_column": "nope"}, "reference column"),
        ({"reference_column": "text"}, "the same column"),
        ({"max_answers": 6}, "too many"),
        ({"labels": [{"name": "a"}]}, "no labels"),
    ):
        refused = await client.post(TASKS, json={"name": "x", "type": "text_to_text", "text_column": "text", **changes})
        assert refused.status_code == 422, why
    other = await client.post(
        TASKS,
        json={
            "name": "k",
            "type": "classification",
            "text_column": "text",
            "labels": [{"name": "a"}],
            "instruction": "x",
        },
    )
    assert other.status_code == 422  # only a text to text task has an instruction


async def test_the_instruction_is_changed(client, ready) -> None:
    task = await make(client)
    changed = await client.patch(f"/api/tasks/{task['id']}", json={"instruction": "Say it in German"})
    assert changed.status_code == 200 and changed.json()["config"]["instruction"] == "Say it in German"
    assert changed.json()["config"]["max_answers"] == 1  # the rest of the config stays


async def test_a_row_is_answered_with_texts_up_to_the_limit(client, ready, db) -> None:
    task = await make(client, max_answers=2)
    done = await write(client, task, "  génial ", "super")
    assert done.status_code == 200 and done.json()["captions"] == ["génial", "super"]
    assert (await write(client, task, "a", "b", "c")).status_code == 422  # more than the task takes
    assert (await write(client, task, "  ")).status_code == 422  # a submitted answer says something
    assert (await write(client, task, status="draft")).status_code == 200  # a draft may be empty
    assert (await write(client, task, "ok", value=3)).status_code == 422  # nothing but texts
    assert (await client.put(answer_url(task), json={"pairs": []})).status_code == 422
    assert len((await db.scalars(select(Annotation))).all()) == 1
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]["captions"] == []


async def test_texts_are_refused_to_the_tasks_that_do_not_write(client, ready) -> None:
    task = await client.post(
        TASKS, json={"name": "k", "type": "classification", "text_column": "text", "labels": [{"name": "a"}]}
    )
    assert (await write(client, task.json(), "hello")).status_code == 422


async def test_the_agreement_is_how_alike_the_texts_are(client, ready, db, login) -> None:
    await share(db, DATASET, "u2", "annotator")
    task = await make(client)
    for who, texts in (("u1", ("the red cat sat", "hello")), ("u2", ("the red cat slept", "hello"))):
        login(who, who)
        for row, text in enumerate(texts):
            assert (await write(client, task, text, row=row)).status_code == 200
    login("u1", "u1")
    got = (await client.get(f"/api/tasks/{task['id']}/agreement")).json()
    assert got["measure"] == "text_similarity"  # a similarity of texts, not a label agreement
    assert (got["rows_compared"], got["rows_disagreeing"], got["annotators"]) == (2, 1, 2)
    assert got["value"] == 0.875  # (3 of 4 words + 1) / 2
    disputed = (await client.get(f"/api/tasks/{task['id']}/disagreements")).json()
    assert disputed["total"] == 1 and disputed["items"][0]["row_index"] == 0
    assert disputed["items"][0]["consensus"]["text"] in ("the red cat sat", "the red cat slept")


async def test_the_texts_are_exported_in_jsonl_and_csv(client, ready, login) -> None:
    task = await make(client, reference_column="label", max_answers=2)
    await write(client, task, "génial", "super", reason="easy")
    await write(client, task, "affreux", row=1)
    jsonl = await client.get(f"/api/tasks/{task['id']}/export")
    assert jsonl.status_code == 200 and 'filename="translate.jsonl"' in jsonl.headers["content-disposition"]
    lines = [json.loads(line) for line in jsonl.text.splitlines()]
    assert lines[0] == {
        "split": "train",
        "row_index": 0,
        "source": "great",
        "reference": "pos",
        "target": "génial",
        "answers": ["génial", "super"],
        "annotator": "ada",
        "reason": "easy",
    }
    assert [x["target"] for x in lines] == ["génial", "affreux"]
    table = list(csv.reader(io.StringIO((await client.get(f"/api/tasks/{task['id']}/export?format=csv")).text)))
    assert table[0] == ["split", "row_index", "source", "reference", "target", "answers", "annotator", "reason"]
    assert table[1][:5] == ["train", "0", "great", "pos", "génial"] and json.loads(table[1][5]) == ["génial", "super"]
    assert (await client.get(f"/api/tasks/{task['id']}/export?format=coco")).status_code == 422
    plain = await make(client, name="plain")
    await write(client, plain, "bien")
    line = json.loads((await client.get(f"/api/tasks/{plain['id']}/export")).text.splitlines()[0])
    assert "reference" not in line  # no column of references, no key
    login("u2", "bob")
    assert (await client.get(f"/api/tasks/{task['id']}/export")).status_code in (403, 404)


async def test_a_model_proposes_a_text_and_the_effort_is_the_distance_on_the_words(client, ready, db) -> None:
    assert (await register(client, "translator", task_types=["text_to_text"], modalities=["text"])).status_code == 200
    task = await make(client)
    run = await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/translator"})
    assert run.status_code == 201, run.text
    batch = (await client.post(url("translator", "ada", "/claim"), json={})).json()
    assert batch["task"]["type"] == "text_to_text" and batch["task"]["config"]["instruction"] == HOW
    assert "great" in [i["text"] for i in batch["items"]]

    def made(row: int, payload: dict) -> dict:
        return {"split": "train", "row_index": row, "payload": payload, "confidence": 0.8}

    sent = await client.post(
        url("translator", "ada", "/results"),
        json={
            "lease": batch["lease"],
            "proposals": [
                made(0, {"captions": ["le chat rouge dort"]}),
                made(1, {"captions": ["le chat rouge dort"]}),
                made(2, {"captions": ["a", "b"]}),  # the task takes one text
                made(3, {"captions": ["  "]}),  # a text that says nothing
                made(4, {"value": 3}),  # not a text
            ],
        },
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["kept"] == 2 and len(sent.json()["rejected"]) == 3
    assert (await db.scalars(select(Annotation))).all() == []  # a proposal is never an answer
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert page[0]["proposal"]["payload"]["captions"] == ["le chat rouge dort"]
    kept = await write(client, task, "le chat rouge dort", proposal_id=page[0]["proposal"]["id"])
    assert kept.json()["origin"] == "model_accepted"
    changed = await write(client, task, "le chat rouge a dormi", row=1, proposal_id=page[1]["proposal"]["id"])
    assert changed.json()["origin"] == "model_edited"
    scores = {d.outcome: (round(d.edit_score, 2), d.task_type) for d in await db.scalars(select(ProposalDecision))}
    assert scores == {"accepted": (0, "text_to_text"), "edited": (0.4, "text_to_text")}  # 2 words changed of 5
