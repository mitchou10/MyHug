"""Preference: a prompt and two outputs, and which one is better."""

import csv
import io
import json
import uuid

import pytest
from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from app.services.annotations import shown_first_of
from tests.routers.test_annotations import DATASET, TASKS, answer_url
from tests.routers.test_dataset_files import part, push
from tests.routers.test_dataset_files import work as work
from tests.routers.test_datasets import create as create_dataset
from tests.routers.test_datasets import share
from tests.routers.test_preannotators import register, url

__all__ = ["work"]

# A prompt, and what two models answered.
PAIRS = b"prompt,model_a,model_b\nsay hi,hello,yo\nsay bye,goodbye,see ya\nadd 1+1,2,3\n"


@pytest.fixture
async def ready(client, login, work) -> None:
    login("u1", "ada")
    await create_dataset(client, visibility="private")
    await push(client, part("train.csv", PAIRS), address=f"/api/datasets/{DATASET}")
    await work()


async def make(client, **changes) -> dict:
    body = {
        "name": "judge",
        "type": "preference",
        "prompt_column": "prompt",
        "output_columns": ["model_a", "model_b"],
        "criteria": ["accuracy", "tone"],
        "instruction": "Pick the better answer",
    }
    response = await client.post(TASKS, json={**body, **changes})
    assert response.status_code == 201, response.text
    return response.json()


def label(task: dict, name: str) -> str:
    return next(x["id"] for x in task["labels"] if x["name"] == name)


async def judge(client, task: dict, better: str, row: int = 0, **body):
    return await client.put(answer_url(task, row=row), json={"label_id": label(task, better), **body})


async def test_the_task_has_three_choices_and_says_which_columns_it_reads(client, ready) -> None:
    task = await make(client)
    assert task["type"] == "preference"
    assert [x["name"] for x in task["labels"]] == ["A", "B", "tie"]  # made with the task, not given
    assert task["config"] == {
        "prompt_column": "prompt",
        "output_columns": ["model_a", "model_b"],
        "criteria": ["accuracy", "tone"],
        "instruction": "Pick the better answer",
    }
    bare = await make(client, name="bare", prompt_column=None, criteria=None, instruction=None)
    assert bare["config"] == {
        "prompt_column": None,
        "output_columns": ["model_a", "model_b"],
        "criteria": [],
        "instruction": "",
    }
    for changes, why in (
        ({"output_columns": ["model_a"]}, "two outputs"),
        ({"output_columns": ["model_a", "model_a"]}, "two different outputs"),
        ({"output_columns": ["model_a", "nope"]}, "a column that is there"),
        ({"prompt_column": "nope"}, "a prompt that is there"),
        ({"prompt_column": "model_a"}, "a prompt that is not an output"),
        ({"output_columns": None}, "outputs"),
        ({"text_column": "prompt"}, "no text column"),
        ({"labels": [{"name": "x"}]}, "no labels"),
        ({"criteria": ["a", "A"]}, "criteria that differ"),
        ({"criteria": [f"c{i}" for i in range(13)]}, "at most 12"),
    ):
        base = {"name": "x", "type": "preference", "output_columns": ["model_a", "model_b"]}
        refused = await client.post(TASKS, json={**base, **changes})
        assert refused.status_code == 422, why
    other = await client.post(
        TASKS,
        json={
            "name": "k",
            "type": "classification",
            "text_column": "prompt",
            "labels": [{"name": "a"}],
            "criteria": ["x"],
        },
    )
    assert other.status_code == 422  # only a preference has criteria


async def test_a_row_carries_the_prompt_the_two_outputs_and_the_one_to_show_first(client, ready, login) -> None:
    task = await make(client)
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert (rows[0]["text"], rows[0]["outputs"]) == ("say hi", ["hello", "yo"])
    assert {r["shown_first"] for r in rows} <= {"A", "B"}
    again = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert [r["shown_first"] for r in again] == [r["shown_first"] for r in rows]  # the same each time


def test_the_order_is_drawn_for_each_person_and_row_and_is_fair() -> None:
    task = uuid.uuid4()
    drawn = [shown_first_of(task, "train", row, who) for who in ("u1", "u2", "u3", "u4") for row in range(100)]
    assert set(drawn) == {"A", "B"}
    assert 0.4 < drawn.count("A") / len(drawn) < 0.6  # neither output is favoured by its position
    assert shown_first_of(task, "train", 3, "u1") == shown_first_of(task, "train", 3, "u1")  # and it is stable


async def test_an_answer_says_which_is_better_with_criteria_and_keeps_the_order_shown(client, ready, db) -> None:
    task = await make(client)
    shown = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["shown_first"]
    done = await judge(client, task, "B", criteria=["tone"], reason="friendlier")
    assert done.status_code == 200, done.text
    got = done.json()
    assert (got["label_id"], got["criteria"], got["reason"], got["shown_first"]) == (
        label(task, "B"),
        ["tone"],
        "friendlier",
        shown,
    )
    assert (await judge(client, task, "tie", criteria=["accuracy", "tone"])).json()["criteria"] == ["accuracy", "tone"]
    assert (await judge(client, task, "A", criteria=["tone", "accuracy"])).json()["criteria"] == [
        "accuracy",
        "tone",
    ]  # task order
    assert (await judge(client, task, "A", criteria=["wit"])).status_code == 422  # not a criterion of the task
    assert (await judge(client, task, "A", criteria=["tone", "tone"])).status_code == 422
    assert (await client.put(answer_url(task), json={"status": "submitted"})).status_code == 422  # says nothing
    assert (await client.put(answer_url(task), json={"status": "draft"})).status_code == 200  # a draft may
    assert (await client.put(answer_url(task), json={"label_id": label(task, "A"), "value": 3})).status_code == 422
    assert (await client.put(answer_url(task), json={"captions": ["x"]})).status_code == 422
    assert len((await db.scalars(select(Annotation))).all()) == 1  # one answer for the row, replaced


async def test_the_answer_goes_with_the_outputs_it_was_given_on(client, ready, db) -> None:
    task = await make(client)
    await judge(client, task, "A")
    answer = (await db.scalars(select(Annotation))).one()
    assert answer.text_sha256  # fingerprinted on the prompt and both outputs


async def test_the_agreement_is_the_one_of_labels(client, ready, db, login) -> None:
    await share(db, DATASET, "u2", "annotator")
    task = await make(client)
    for who, picks in (("u1", ("A", "B", "A")), ("u2", ("A", "A", "tie"))):
        login(who, who)
        for row, pick in enumerate(picks):
            assert (await judge(client, task, pick, row=row)).status_code == 200
    login("u1", "u1")
    got = (await client.get(f"/api/tasks/{task['id']}/agreement")).json()
    assert got["measure"] == "krippendorff_alpha"
    assert (got["rows_compared"], got["rows_disagreeing"], got["annotators"]) == (3, 2, 2)


async def test_the_sources_are_counted_wins_ties_losses_and_ranked(client, ready, login) -> None:
    task = await make(client)
    assert (await judge(client, task, "A", row=0)).status_code == 200  # model_a wins
    assert (await judge(client, task, "A", row=1)).status_code == 200  # model_a wins
    assert (await judge(client, task, "B", row=2)).status_code == 200  # model_b wins
    stats = (await client.get(f"/api/tasks/{task['id']}/preferences")).json()
    assert (stats["answers"], stats["rows"], stats["ties"]) == (3, 3, 0)
    assert [(s["name"], s["wins"], s["ties"], s["losses"]) for s in stats["sources"]] == [
        ("model_a", 2, 0, 1),
        ("model_b", 1, 0, 2),
    ]
    assert stats["sources"][0]["win_rate"] == pytest.approx(2 / 3)
    assert stats["first_wins"] + stats["second_wins"] == 3  # each win was in one position or the other
    assert (await judge(client, task, "tie", row=2)).status_code == 200  # the third row becomes a tie
    again = (await client.get(f"/api/tasks/{task['id']}/preferences")).json()
    assert (again["ties"], again["sources"][0]["win_rate"]) == (1, pytest.approx((2 + 0.5) / 3))
    plain = await client.post(
        TASKS, json={"name": "k", "type": "classification", "text_column": "prompt", "labels": [{"name": "a"}]}
    )
    assert (await client.get(f"/api/tasks/{plain.json()['id']}/preferences")).status_code == 422
    login("u2", "bob")
    assert (await client.get(f"/api/tasks/{task['id']}/preferences")).status_code in (403, 404)


async def test_the_answers_are_exported_as_chosen_and_rejected(client, ready, login) -> None:
    task = await make(client)
    await judge(client, task, "A", row=0, criteria=["tone"], reason="polite")
    await judge(client, task, "B", row=1)
    await judge(client, task, "tie", row=2)
    jsonl = await client.get(f"/api/tasks/{task['id']}/export")
    assert jsonl.status_code == 200 and 'filename="judge.jsonl"' in jsonl.headers["content-disposition"]
    lines = [json.loads(line) for line in jsonl.text.splitlines()]
    assert lines[0] == {
        "split": "train",
        "row_index": 0,
        "prompt": "say hi",
        "chosen": "hello",
        "rejected": "yo",
        "criteria": ["tone"],
        "annotator": "ada",
        "reason": "polite",
    }
    assert [(x["chosen"], x["rejected"]) for x in lines] == [
        ("hello", "yo"),
        ("see ya", "goodbye"),
    ]  # a tie teaches nothing
    table = list(csv.reader(io.StringIO((await client.get(f"/api/tasks/{task['id']}/export?format=csv")).text)))
    assert table[0][:6] == ["split", "row_index", "prompt", "output_a", "output_b", "better"]
    assert [row[5] for row in table[1:]] == ["A", "B", "tie"]  # every answer, ties too
    assert table[3][6:8] == ["", ""]
    assert (await client.get(f"/api/tasks/{task['id']}/export?format=coco")).status_code == 422
    login("u2", "bob")
    assert (await client.get(f"/api/tasks/{task['id']}/export")).status_code in (403, 404)


async def test_a_model_judges_and_a_person_keeps_or_corrects(client, ready, db) -> None:
    assert (await register(client, "judge-bot", task_types=["preference"], modalities=["text"])).status_code == 200
    task = await make(client)
    run = await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/judge-bot"})
    assert run.status_code == 201, run.text
    batch = (await client.post(url("judge-bot", "ada", "/claim"), json={})).json()
    assert batch["task"]["type"] == "preference" and batch["task"]["config"]["output_columns"] == ["model_a", "model_b"]
    first = batch["items"][0]
    assert first["columns"] == ["prompt", "model_a", "model_b"] and first["values"][0] == "say hi"  # the whole row

    def made(row: int, payload: dict) -> dict:
        return {"split": "train", "row_index": row, "payload": payload, "confidence": 0.9}

    sent = await client.post(
        url("judge-bot", "ada", "/results"),
        json={
            "lease": batch["lease"],
            "proposals": [
                made(0, {"label_id": label(task, "A")}),
                made(1, {"label_id": label(task, "A")}),
                made(2, {"captions": ["x"]}),  # not a choice
            ],
        },
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["kept"] == 2 and len(sent.json()["rejected"]) == 1
    assert (await db.scalars(select(Annotation))).all() == []  # a proposal is never an answer
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert page[0]["proposal"]["payload"]["label_id"] == label(task, "A")
    kept = await judge(client, task, "A", proposal_id=page[0]["proposal"]["id"])
    assert kept.json()["origin"] == "model_accepted"
    changed = await judge(client, task, "B", row=1, proposal_id=page[1]["proposal"]["id"])
    assert changed.json()["origin"] == "model_edited"
    outcomes = {d.outcome: d.task_type for d in await db.scalars(select(ProposalDecision))}
    assert outcomes == {"accepted": "preference", "edited": "preference"}
