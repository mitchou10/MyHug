import pytest
from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from tests.routers.test_dataset_files import work as work
from tests.routers.test_image_annotation import answer_url, label, make
from tests.routers.test_image_annotation import ready as ready  # ada's images: 3 in train, 1 in test
from tests.routers.test_preannotators import register, url

__all__ = ["ready", "work"]

KINDS = ["image_classification", "image_caption", "image_vqa"]


async def give(client, task: dict, **changes):
    return await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/vision", **changes})


async def claim(client) -> dict:
    response = await client.post(url("vision", "ada", "/claim"), json={})
    assert response.status_code == 200, response.text
    return response.json()


async def results(client, lease: str, proposals: list[dict]):
    return await client.post(url("vision", "ada", "/results"), json={"lease": lease, "proposals": proposals})


def made(row: int, payload: dict, split: str = "train") -> dict:
    return {"split": split, "row_index": row, "payload": payload, "confidence": 0.7}


@pytest.fixture
async def vision(client, ready):
    assert (await register(client, "vision", task_types=KINDS, modalities=["image"])).status_code == 200


async def test_a_preannotator_takes_the_images_with_an_address_that_opens_each_one(client, ready, vision) -> None:
    task = await make(client)
    run = await give(client, task)
    assert run.status_code == 201, run.text
    assert (run.json()["expected"], run.json()["queue"]["todo"]) == (4, 4)  # the images, not the files of the dataset
    batch = await claim(client)
    assert batch["task"]["type"] == "image_classification"
    assert [i["ref"] for i in batch["items"]] == ["test:0", "train:0", "train:1", "train:2"]
    first = batch["items"][1]
    assert first["text"] is None and first["columns"] is None and first["values"] is None
    assert (first["image"]["path"], first["image"]["width"], first["image"]["height"]) == ("train/a.png", 640, 480)
    assert first["image"]["content_type"] == "image/png"
    assert first["image"]["url"].startswith("memory://get/")  # an address of the storage, not of the API


async def test_a_classification_of_images_is_proposed_decided_and_counted_as_an_image(
    client, ready, vision, db
) -> None:
    task = await make(client)
    assert (await give(client, task)).status_code == 201
    batch = await claim(client)
    stop, yield_ = label(task, "stop"), label(task, "yield")
    sent = await results(client, batch["lease"], [made(0, {"label_id": stop}), made(1, {"label_id": yield_})])
    assert sent.status_code == 200 and sent.json()["kept"] == 2, sent.text
    assert (await db.scalars(select(Annotation))).all() == []  # a proposal is never an answer
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert page[0]["proposal"]["payload"]["label_id"] == stop and page[0]["image"]["path"] == "train/a.png"
    kept = await client.put(answer_url(task, row=0), json={"label_id": stop, "proposal_id": page[0]["proposal"]["id"]})
    assert kept.json()["origin"] == "model_accepted"
    changed = await client.put(
        answer_url(task, row=1), json={"label_id": stop, "proposal_id": page[1]["proposal"]["id"]}
    )
    assert changed.json()["origin"] == "model_edited"
    decisions = {d.outcome: (d.edit_score, d.modality, d.task_type) for d in await db.scalars(select(ProposalDecision))}
    assert decisions == {
        "accepted": (0, "image", "image_classification"),
        "edited": (1, "image", "image_classification"),
    }


async def test_a_task_that_allows_several_labels_is_proposed_labels_and_the_effort_is_by_overlap(
    client, ready, vision, db
) -> None:
    task = await make(client, multiple=True)
    assert (await give(client, task)).status_code == 201
    batch = await claim(client)
    stop, yield_ = label(task, "stop"), label(task, "yield")
    wrong = made(2, {"label_id": stop})  # one label for a task of several
    sent = (await results(client, batch["lease"], [made(0, {"labels": [stop, yield_]}), wrong])).json()
    assert sent["kept"] == 1 and [r["index"] for r in sent["rejected"]] == [1]
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert sorted(page[0]["proposal"]["payload"]["labels"]) == sorted([stop, yield_])
    answer = await client.put(
        answer_url(task, row=0), json={"labels": [stop], "proposal_id": page[0]["proposal"]["id"]}
    )
    assert answer.json()["origin"] == "model_edited"
    (decision,) = (await db.scalars(select(ProposalDecision))).all()
    assert decision.edit_score == 0.5  # one of the two labels kept: half of the work was redone


async def test_captions_are_proposed_and_an_empty_one_is_refused(client, ready, vision, db) -> None:
    task = await make(client, name="describe", type="image_caption", labels=[])
    assert (await give(client, task)).status_code == 201
    batch = await claim(client)
    sent = await results(
        client,
        batch["lease"],
        [
            made(0, {"captions": ["a stop sign"]}),
            made(1, {"captions": ["a sign", " "]}),
            made(2, {"captions": []}),
            made(3, {"label_id": None, "captions": None, "value": 1}),
        ][:3],
    )
    assert sent.json()["kept"] == 1 and [r["index"] for r in sent.json()["rejected"]] == [1, 2]
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert page[0]["proposal"]["payload"]["captions"] == ["a stop sign"]
    answer = await client.put(
        answer_url(task, row=0), json={"captions": ["a red stop sign"], "proposal_id": page[0]["proposal"]["id"]}
    )
    assert answer.json()["origin"] == "model_edited"
    (decision,) = (await db.scalars(select(ProposalDecision))).all()
    assert 0 < decision.edit_score < 1  # the text was changed a little, not redone


async def test_questions_about_an_image_are_proposed_with_typed_answers_and_no_passages(client, ready, vision) -> None:
    task = await make(client, name="ask", type="image_vqa", labels=[])
    assert (await give(client, task)).status_code == 201
    batch = await claim(client)
    good = {"pairs": [{"question": "What does it say?", "answer": "stop"}]}
    passage = {"pairs": [{"question": "What?", "answer": "stop", "answer_span": {"start": 0, "end": 4}}]}
    sent = (await results(client, batch["lease"], [made(0, good), made(1, passage)])).json()
    assert sent["kept"] == 1 and [r["index"] for r in sent["rejected"]] == [1]
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    kept = await client.put(
        answer_url(task, row=0),
        json={"pairs": [{"question": "What does it say?", "answer": "stop"}], "proposal_id": page[0]["proposal"]["id"]},
    )
    assert kept.json()["origin"] == "model_accepted"


async def test_a_model_that_sends_its_own_proposals_knows_the_images_of_the_task(client, ready) -> None:
    task = await make(client)
    run = (
        await client.post(f"/api/tasks/{task['id']}/preannotations", json={"model": "acme/vit", "version": "1"})
    ).json()
    stop = label(task, "stop")
    items = [
        {"split": "train", "row_index": 2, "payload": {"label_id": stop}},
        {"split": "test", "row_index": 0, "payload": {"label_id": stop}},
        {"split": "test", "row_index": 1, "payload": {"label_id": stop}},  # there is one image in test
        {"split": "train", "row_index": 0, "payload": {"label_id": stop, "captions": ["a sign"]}},
    ]
    sent = (await client.post(f"/api/preannotations/{run['id']}/proposals", json={"items": items})).json()
    assert sent["created"] == 2 and [r["index"] for r in sent["rejected"]] == [2, 3]


async def test_a_preannotator_that_reads_only_text_is_not_given_images(client, ready) -> None:
    assert (await register(client, "vision", task_types=KINDS, modalities=["text"])).status_code == 200
    task = await make(client)
    refused = await give(client, task)
    assert refused.status_code == 422, refused.text
