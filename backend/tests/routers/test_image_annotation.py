import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Annotation, AnnotationCaption, AnnotationChoice
from tests.routers.test_dataset_files import part, push
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_datasets import create as create_dataset
from tests.routers.test_datasets import share
from tests.services.test_image_size import jpeg, png

DATASET = "ada/street-signs"
TASKS = f"/api/datasets/{DATASET}/tasks"


@pytest.fixture
async def ready(client: httpx2.AsyncClient, login, work) -> None:
    """A dataset of images of ada's: three in train, one in test, and a file that is not an image."""
    login("u1", "ada")
    await create_dataset(client, "street-signs", modality="image", visibility="private")
    await push(
        client,
        part("train/a.png", png(640, 480), "image/png"),
        part("train/b.jpg", jpeg(320, 200), "image/jpeg"),
        part("train/c.png", png(10, 10), "image/png"),
        part("test/d.png", png(50, 40), "image/png"),
        part("README.md", b"signs", "text/markdown"),
        address=f"/api/datasets/{DATASET}",
    )
    await work()


async def make(client: httpx2.AsyncClient, **changes) -> dict:
    body = {"name": "kind", "type": "image_classification", "labels": [{"name": "stop"}, {"name": "yield"}]}
    response = await client.post(TASKS, json={**body, **changes})
    assert response.status_code == 201, response.text
    return response.json()


def label(task: dict, name: str) -> str:
    return next(x["id"] for x in task["labels"] if x["name"] == name)


def answer_url(task: dict, split: str = "train", row: int = 0) -> str:
    return f"/api/tasks/{task['id']}/rows/{split}/{row}/annotation"


# ---- the rows are the images


async def test_the_rows_are_the_images_with_their_size_and_where_to_fetch_them(client, ready) -> None:
    task = await make(client)
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()
    assert (page["split"], page["splits"], page["total"], page["columns"]) == ("train", ["train", "test"], 3, [])
    assert [r["image"]["path"] for r in page["rows"]] == ["train/a.png", "train/b.jpg", "train/c.png"]
    assert [(r["image"]["width"], r["image"]["height"]) for r in page["rows"]] == [(640, 480), (320, 200), (10, 10)]
    assert page["rows"][0]["image"]["url"] == f"/api/datasets/{DATASET}/files/train/a.png?version=1"
    assert all(r["text"] == "" and r["values"] == [] and r["mine"] is None for r in page["rows"])
    test = (await client.get(f"/api/tasks/{task['id']}/rows?split=test")).json()
    assert [r["image"]["path"] for r in test["rows"]] == ["test/d.png"]
    window = (await client.get(f"/api/tasks/{task['id']}/rows?offset=1&limit=1")).json()
    assert [(r["row_index"], r["image"]["path"]) for r in window["rows"]] == [(1, "train/b.jpg")]
    assert (await client.get(f"/api/tasks/{task['id']}/rows?split=nope")).status_code == 404
    assert (await client.get(f"/api/tasks/{task['id']}/rows?filter=todo")).status_code == 422


async def test_the_url_of_an_image_leads_to_its_file(client, ready) -> None:
    task = await make(client)
    url = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["image"]["url"]
    answer = await client.get(url, follow_redirects=False)
    assert answer.status_code == 302


async def test_a_task_on_images_needs_a_dataset_of_images_and_the_other_way_round(client, ready, login) -> None:
    for changes in ({"type": "classification", "text_column": "text"}, {"type": "row_label"}):
        refused = await client.post(TASKS, json={"name": "x", "labels": [{"name": "a"}], **changes})
        assert refused.status_code == 422, changes
    await create_dataset(client, "words")
    refused = await client.post("/api/datasets/ada/words/tasks", json={"name": "x", "type": "image_caption"})
    assert refused.status_code == 422
    assert "images" in refused.json()["detail"]


async def test_the_labels_of_each_task_on_images(client, ready) -> None:
    for changes in ({"type": "image_caption"}, {"type": "image_vqa"}):
        assert (
            await client.post(TASKS, json={"name": changes["type"], "labels": [{"name": "a"}], **changes})
        ).status_code == 422
        assert (await client.post(TASKS, json={"name": changes["type"], **changes})).status_code == 201
    assert (await client.post(TASKS, json={"name": "nothing", "type": "image_classification"})).status_code == 422
    assert (await client.post(TASKS, json={"name": "m", "type": "image_caption", "multiple": True})).status_code == 422


# ---- classification


async def test_one_label_per_image(client, ready, db: AsyncSession) -> None:
    task = await make(client)
    stop = label(task, "stop")
    saved = await client.put(answer_url(task), json={"label_id": stop, "reason": "red octagon"})
    assert saved.status_code == 200, saved.text
    assert (saved.json()["label_id"], saved.json()["labels"], saved.json()["reason"]) == (stop, [], "red octagon")
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]["label_id"] == stop
    assert (await client.put(answer_url(task, row=1), json={"labels": [stop]})).status_code == 422  # one label only
    assert (await client.put(answer_url(task, row=1), json={})).status_code == 422
    assert (
        await client.put(answer_url(task, row=1), json={"label_id": "00000000-0000-0000-0000-000000000000"})
    ).status_code == 422
    assert (await client.put(answer_url(task, row=9), json={"label_id": stop})).status_code == 404
    assert (await client.put(answer_url(task, split="nope"), json={"label_id": stop})).status_code == 404
    progress = (await client.get(f"/api/tasks/{task['id']}/progress")).json()
    assert (progress["total"], progress["mine"], progress["by_label"]) == (4, 1, [{"label_id": stop, "answers": 1}])
    assert (await db.execute(select(func.count()).select_from(Annotation))).scalar_one() == 1


async def test_several_labels_when_the_task_allows_them(client, ready, db: AsyncSession) -> None:
    task = await make(client, multiple=True)
    assert task["config"] == {"multiple": True}
    stop, yield_ = label(task, "stop"), label(task, "yield")
    saved = await client.put(answer_url(task), json={"labels": [yield_, stop, yield_]})
    assert saved.status_code == 200, saved.text
    assert (saved.json()["label_id"], saved.json()["labels"]) == (None, [yield_, stop])  # in the order given, once each
    assert (await client.put(answer_url(task), json={"label_id": stop})).status_code == 422
    assert (await client.put(answer_url(task), json={"labels": []})).status_code == 422
    assert (await client.put(answer_url(task), json={"labels": [stop]})).json()["labels"] == [stop]  # replaced
    assert (await db.execute(select(func.count()).select_from(AnnotationChoice))).scalar_one() == 1
    assert (await client.put(answer_url(task, row=1), json={"labels": [], "status": "draft"})).status_code == 200
    usage = (await client.get(f"/api/tasks/{task['id']}/progress")).json()["by_label"]
    assert usage == [{"label_id": stop, "answers": 1}]


async def test_taking_back_an_answer_takes_its_labels(client, ready, db: AsyncSession) -> None:
    task = await make(client, multiple=True)
    await client.put(answer_url(task), json={"labels": [label(task, "stop")]})
    assert (await client.delete(answer_url(task))).status_code == 204
    assert (await db.execute(select(func.count()).select_from(AnnotationChoice))).scalar_one() == 0


# ---- captions


async def test_an_image_is_described_with_one_or_several_captions(client, ready, db: AsyncSession) -> None:
    task = await make(client, name="describe", type="image_caption", labels=[])
    saved = await client.put(answer_url(task), json={"captions": ["  A stop sign. ", "", "Red and white"]})
    assert saved.status_code == 200, saved.text
    assert saved.json()["captions"] == ["A stop sign.", "Red and white"]
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]["captions"] == [
        "A stop sign.",
        "Red and white",
    ]
    assert (await client.put(answer_url(task), json={"captions": ["Only one"]})).json()["captions"] == ["Only one"]
    assert (await db.execute(select(func.count()).select_from(AnnotationCaption))).scalar_one() == 1
    for bad in (
        {},
        {"captions": []},
        {"captions": ["  "]},
        {"captions": ["x"] * 11},
        {"captions": ["x"], "label_id": label(await make(client, name="k2"), "stop")},
    ):
        assert (await client.put(answer_url(task, row=1), json=bad)).status_code == 422, bad
    assert (await client.put(answer_url(task, row=1), json={"captions": [], "status": "draft"})).status_code == 200
    assert (await client.put(answer_url(task, row=2), json={"captions": ["x" * 2001]})).status_code == 422


# ---- questions


async def test_questions_about_an_image_are_answered_by_typing(client, ready) -> None:
    task = await make(client, name="ask", type="image_vqa", labels=[])
    pairs = [{"question": "What does it say?", "answer": "STOP"}, {"question": "What colour?", "answer": "Red"}]
    saved = await client.put(answer_url(task), json={"pairs": pairs})
    assert saved.status_code == 200, saved.text
    assert [(p["question"], p["answer"], p["answer_span"], p["sources"]) for p in saved.json()["pairs"]] == [
        ("What does it say?", "STOP", None, []),
        ("What colour?", "Red", None, []),
    ]
    in_text = {"question": "q", "answer": "a", "answer_span": {"start": 0, "end": 1}}
    assert (
        await client.put(answer_url(task, row=1), json={"pairs": [in_text]})
    ).status_code == 422  # no text to point to
    assert (
        await client.put(
            answer_url(task, row=1),
            json={"pairs": [{"question": "q", "answer": "a", "sources": [{"start": 0, "end": 1}]}]},
        )
    ).status_code == 422
    assert (
        await client.put(answer_url(task, row=1), json={"pairs": [{"question": " ", "answer": "a"}]})
    ).status_code == 422
    assert (await client.put(answer_url(task, row=1), json={"captions": ["x"]})).status_code == 422


# ---- who may do what


async def test_each_role_on_a_task_on_images(client, ready, db: AsyncSession, login) -> None:
    task = await make(client)
    stop = label(task, "stop")
    await share(db, DATASET, "u2", "reader")
    await share(db, DATASET, "u3", "annotator")
    login("u2", "bob")
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["image"]["width"] == 640
    assert (await client.put(answer_url(task), json={"label_id": stop})).status_code == 403
    login("u3", "eve")
    assert (await client.put(answer_url(task), json={"label_id": stop})).status_code == 200
    login("u9", "mallory")  # a private dataset looks like it does not exist
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).status_code == 404
    login("u1", "ada")
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "closed"})
    assert (await client.put(answer_url(task, row=1), json={"label_id": stop})).status_code == 409


async def test_a_new_version_with_other_images_moves_the_rows_and_the_answers_keep_their_fingerprint(
    client, ready, db: AsyncSession, work
) -> None:
    task = await make(client)
    await client.put(answer_url(task), json={"label_id": label(task, "stop")})
    before = (await db.execute(select(Annotation.text_sha256, Annotation.version_number))).one()
    await push(client, part("train/0.png", png(5, 5), "image/png"), address=f"/api/datasets/{DATASET}")
    await work()
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()
    assert page["total"] == 4 and page["rows"][0]["image"]["path"] == "train/0.png"
    assert before[1] == 1 and len(before[0]) == 64
