import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.db import get_db
from app.main import app
from app.models import Annotation, InteractiveCall, Proposal
from tests.routers.test_dataset_files import work as work
from tests.routers.test_image_annotation import answer_url, label, make
from tests.routers.test_image_annotation import ready as ready  # ada's images: 3 in train, 1 in test
from tests.routers.test_preannotators import register, url

__all__ = ["ready", "work"]

CLICK = {"points": [{"x": 0.4, "y": 0.5}]}
SHAPE = [[0.2, 0.2], [0.6, 0.2], [0.6, 0.7], [0.2, 0.7]]


@pytest.fixture(autouse=True)
async def a_session_each(db):
    """The person and the preannotator ask at the same time: each request has its own session, as in production."""
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def fresh():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = fresh
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
def quick(monkeypatch) -> None:
    monkeypatch.setattr(settings, "INTERACTIVE_WAIT_SECONDS", 3)
    monkeypatch.setattr(settings, "INTERACTIVE_DEADLINE_SECONDS", 4)


async def sam(client, **changes):
    return await register(
        client, "sam", task_types=["image_segmentation", "image_detection"], interactive=True, **changes
    )


def suggest_url(task: dict, row: int = 0, split: str = "train") -> str:
    return f"/api/tasks/{task['id']}/rows/{split}/{row}/suggest"


async def serve_one(client, points=SHAPE, error=None) -> dict:
    """What a preannotator does: takes the call, then answers it."""
    taken = (await client.post(url("sam", "ada", "/calls/claim"))).json()
    if taken["id"] is not None:
        body = {"error": error} if error else {"points": points}
        done = await client.post(url("sam", "ada", f"/calls/{taken['id']}/answer"), json=body)
        assert done.status_code == 204, done.text
    return taken


async def test_a_click_gives_a_polygon_that_is_only_a_draft(client, ready, db) -> None:
    assert (await sam(client)).status_code == 200
    task = await make(client, name="outlines", type="image_segmentation")
    stop = label(task, "stop")
    assert (await client.get(f"/api/tasks/{task['id']}/interactive")).json() == {
        "available": True,
        "preannotator": "ada/sam",
    }
    asked, taken = await asyncio.gather(
        client.post(suggest_url(task), json={**CLICK, "label_id": stop}), serve_one(client)
    )
    assert asked.status_code == 200, asked.text
    assert asked.json() == {"points": SHAPE, "label_id": stop, "preannotator": "ada/sam"}
    assert taken["prompt"]["points"] == [{"x": 0.4, "y": 0.5, "positive": True}] and taken["image"]["url"]
    assert taken["task"]["type"] == "image_segmentation" and [x["name"] for x in taken["labels"]] == ["stop", "yield"]
    # nothing is stored for a model: no proposal, no answer
    assert (await db.scalars(select(Proposal))).all() == [] and (await db.scalars(select(Annotation))).all() == []
    # the person corrects it and validates: a human answer, with no proposal behind it
    done = await client.put(
        answer_url(task, row=0), json={"objects": [{"label_id": stop, "points": SHAPE}], "status": "submitted"}
    )
    assert done.json()["origin"] == "human" and done.json()["proposal_id"] is None


async def test_a_box_is_a_prompt_too_and_a_prompt_is_checked(client, ready) -> None:
    await sam(client)
    task = await make(client, name="outlines", type="image_detection")
    for bad in (
        {},  # nothing pointed at
        {"box": [0.5, 0.5, 0.2, 0.2]},  # backwards
        {"points": [{"x": 1.5, "y": 0.5}]},  # outside of the image
        {"points": [{"x": 0.5, "y": 0.5}] * 21},  # too many
        {**CLICK, "label_id": "0" * 8 + "-0000-0000-0000-" + "0" * 12},  # not a label of the task
    ):
        assert (await client.post(suggest_url(task), json=bad)).status_code in (404, 422), bad
    assert (await client.post(suggest_url(task, row=9), json=CLICK)).status_code == 404
    asked, taken = await asyncio.gather(
        client.post(suggest_url(task), json={"box": [0.1, 0.1, 0.8, 0.8]}), serve_one(client)
    )
    assert asked.status_code == 200 and taken["prompt"]["box"] == [0.1, 0.1, 0.8, 0.8]


async def test_nobody_there_or_not_answering_in_time_is_an_error_the_person_can_go_on_from(
    client, ready, monkeypatch
) -> None:
    task = await make(client, name="outlines", type="image_segmentation")
    assert (await client.get(f"/api/tasks/{task['id']}/interactive")).json()["available"] is False
    assert (await client.post(suggest_url(task), json=CLICK)).status_code == 409
    await register(client, "batch", task_types=["image_segmentation"])  # does not answer interactively
    assert (await client.post(suggest_url(task), json=CLICK)).status_code == 409
    await sam(client)
    monkeypatch.setattr(settings, "INTERACTIVE_DEADLINE_SECONDS", 1)
    assert (await client.post(suggest_url(task), json=CLICK)).status_code == 504  # nobody takes it
    late = (await client.post(url("sam", "ada", "/calls/claim"))).json()
    assert late["id"] is None  # the person stopped waiting: the call is not given any more


async def test_what_the_preannotator_cannot_do_or_does_badly_is_told(client, ready) -> None:
    await sam(client)
    task = await make(client, name="outlines", type="image_segmentation")
    asked, _ = await asyncio.gather(
        client.post(suggest_url(task), json=CLICK), serve_one(client, error="no object here")
    )
    assert asked.status_code == 502 and "no object here" in asked.json()["detail"]
    asked, _ = await asyncio.gather(
        client.post(suggest_url(task), json=CLICK), serve_one(client, points=[[0.1, 0.1], [0.9, 0.9]])
    )
    assert asked.status_code == 502 and "not valid" in asked.json()["detail"]  # two points are not a polygon


async def test_a_call_is_answered_once_and_only_by_the_one_that_took_it(client, ready, db) -> None:
    await sam(client)
    task = await make(client, name="outlines", type="image_segmentation")
    asked, taken = await asyncio.gather(client.post(suggest_url(task), json=CLICK), serve_one(client))
    assert asked.status_code == 200
    again = await client.post(url("sam", "ada", f"/calls/{taken['id']}/answer"), json={"points": SHAPE})
    assert again.status_code == 409
    nobody = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    assert (await client.post(url("sam", "ada", f"/calls/{nobody}/answer"), json={"points": SHAPE})).status_code == 409
    assert (await client.post(url("sam", "ada", f"/calls/{taken['id']}/answer"), json={})).status_code in (409, 422)
    assert (await db.scalars(select(InteractiveCall))).one().status == "done"


async def test_the_calls_of_a_person_are_limited_by_the_minute(client, ready, monkeypatch) -> None:
    await sam(client)
    task = await make(client, name="outlines", type="image_segmentation")
    monkeypatch.setattr(settings, "INTERACTIVE_CALLS_PER_MINUTE", 2)
    monkeypatch.setattr(settings, "INTERACTIVE_DEADLINE_SECONDS", 1)
    for _ in range(2):
        assert (await client.post(suggest_url(task), json=CLICK)).status_code == 504
    assert (await client.post(suggest_url(task), json=CLICK)).status_code == 429


async def test_only_a_task_of_shapes_and_only_a_preannotator_of_shapes_are_interactive(client, ready) -> None:
    task = await make(client, name="kinds", type="image_classification")
    assert (await client.post(suggest_url(task), json=CLICK)).status_code == 422
    assert (await client.get(f"/api/tasks/{task['id']}/interactive")).json()["available"] is False
    refused = await register(client, "sam", task_types=["image_classification"], interactive=True)
    assert refused.status_code == 422
