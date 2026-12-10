"""A rating: a number on the scale of the task, given to a whole image, sound, video or series."""

import csv
import io
import json

from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from tests.routers.test_dataset_files import work as work
from tests.routers.test_datasets import share
from tests.routers.test_image_annotation import DATASET, TASKS, answer_url
from tests.routers.test_image_annotation import ready as ready  # ada's images: 3 in train, 1 in test
from tests.routers.test_preannotators import register, url
from tests.routers.test_timed_annotation import series as series
from tests.routers.test_timed_annotation import sounds as sounds
from tests.routers.test_timed_annotation import videos as videos

__all__ = ["ready", "series", "sounds", "videos", "work"]

SCALE = {"min": 1, "max": 5, "step": 1, "min_label": "poor", "max_label": "excellent"}


async def make(client, tasks: str = TASKS, type: str = "image_rating", **changes) -> dict:
    response = await client.post(tasks, json={"name": "quality", "type": type, "scale": SCALE, **changes})
    assert response.status_code == 201, response.text
    return response.json()


async def rate(client, task: dict, value, row: int = 0, **body):
    return await client.put(answer_url(task, row=row), json={"value": value, **body})


async def test_a_rating_has_a_scale_and_no_labels(client, ready) -> None:
    task = await make(client)
    assert (task["type"], task["labels"]) == ("image_rating", [])
    assert task["config"] == {**SCALE, "unit": None}
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()
    assert (rows["total"], rows["rows"][0]["image"]["path"]) == (3, "train/a.png")  # the rows are the images
    for body, why in (
        ({"scale": None}, "needs its scale"),
        ({"labels": [{"name": "good"}]}, "no labels"),
        ({"scale": {"min": 5, "max": 1}}, "minimum"),
        ({"scale": {"min": 1, "max": 5, "step": 0}}, "step"),
    ):
        refused = await client.post(TASKS, json={"name": "other", "type": "image_rating", "scale": SCALE, **body})
        assert refused.status_code == 422, why
    only = await client.post(
        TASKS, json={"name": "k", "type": "image_classification", "labels": [{"name": "a"}], "scale": SCALE}
    )
    assert only.status_code == 422  # only a regression or a rating has a scale


async def rated_element(client, tasks: str, type: str) -> None:
    task = await make(client, tasks, type)
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()
    assert page["total"] >= 1 and page["rows"][0]["mine"] is None
    answered = await rate(client, task, 4)
    assert answered.status_code == 200 and answered.json()["value"] == 4
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]["value"] == 4
    assert (await rate(client, task, 9)).status_code == 422  # outside of the scale


async def test_a_sound_is_rated(client, sounds) -> None:
    await rated_element(client, sounds, "audio_rating")


async def test_a_video_is_rated(client, videos) -> None:
    await rated_element(client, videos, "video_rating")


async def test_a_series_is_rated(client, series) -> None:
    await rated_element(client, series, "timeseries_rating")


async def test_a_rating_is_a_number_within_the_scale_and_nothing_else(client, ready, db) -> None:
    task = await make(client)
    assert (await rate(client, task, 3.5)).json()["value"] == 3.5  # the field is free: not only multiples of the step
    assert (await rate(client, task, 5)).json()["value"] == 5  # again replaces
    assert len((await db.scalars(select(Annotation))).all()) == 1
    for body in ({"value": 0}, {"value": 6}, {"value": None}):
        assert (await client.put(answer_url(task, row=1), json=body)).status_code == 422
    stop = {"labels": [], "captions": ["a sign"], "label_id": "00000000-0000-0000-0000-000000000000"}
    for field, given in stop.items():
        assert (await rate(client, task, 3, row=1, **{field: given})).status_code == 422, field
    assert (await client.delete(answer_url(task, row=0))).status_code == 204
    assert (await db.scalars(select(Annotation))).all() == []


async def test_a_number_is_refused_to_the_tasks_that_do_not_rate(client, ready) -> None:
    kind = await client.post(TASKS, json={"name": "kind", "type": "image_classification", "labels": [{"name": "stop"}]})
    task = kind.json()
    assert (await rate(client, task, 3)).status_code == 422


async def test_the_scale_is_changed_and_the_ratings_given_stay(client, ready) -> None:
    task = await make(client)
    await rate(client, task, 5)
    changed = await client.patch(f"/api/tasks/{task['id']}", json={"scale": {"min": 0, "max": 3, "step": 1}})
    assert changed.status_code == 200 and changed.json()["config"]["max"] == 3
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]["value"] == 5
    assert (await rate(client, task, 5, row=1)).status_code == 422  # but not a new one outside of it


async def test_the_agreement_is_a_distance_on_the_scale(client, ready, db, login) -> None:
    await share(db, DATASET, "u2", "annotator")
    task = await make(client)
    for who, values in (("u1", (5, 1)), ("u2", (5, 2))):
        login(who, who)
        for row, value in enumerate(values):
            assert (await rate(client, task, value, row=row)).status_code == 200
    login("u1", "u1")
    got = (await client.get(f"/api/tasks/{task['id']}/agreement")).json()
    assert got["measure"] == "krippendorff_alpha"  # of numbers: the distance between two is how far apart they are
    assert (got["rows_compared"], got["rows_disagreeing"], got["annotators"]) == (2, 1, 2)
    assert 0 < got["value"] < 1


async def test_the_ratings_are_exported_in_jsonl_and_csv(client, ready, db, login) -> None:
    task = await make(client)
    await rate(client, task, 4, reason="sharp")
    await rate(client, task, 2, row=2)
    jsonl = await client.get(f"/api/tasks/{task['id']}/export")
    assert jsonl.status_code == 200 and 'filename="quality.jsonl"' in jsonl.headers["content-disposition"]
    lines = [json.loads(line) for line in jsonl.text.splitlines()]
    assert lines == [
        {"split": "train", "row_index": 0, "path": "train/a.png", "value": 4.0, "annotator": "ada", "reason": "sharp"},
        {"split": "train", "row_index": 2, "path": "train/c.png", "value": 2.0, "annotator": "ada", "reason": None},
    ]
    table = list(csv.reader(io.StringIO((await client.get(f"/api/tasks/{task['id']}/export?format=csv")).text)))
    assert table[0] == ["split", "row_index", "path", "value", "annotator", "reason"]
    assert table[1] == ["train", "0", "train/a.png", "4.0", "ada", "sharp"] and table[2][5] == ""
    assert (await client.get(f"/api/tasks/{task['id']}/export?format=coco")).status_code == 422
    login("u2", "bob")
    assert (await client.get(f"/api/tasks/{task['id']}/export")).status_code in (403, 404)  # not the people who edit


async def test_a_model_proposes_a_rating_and_the_effort_is_the_distance_on_the_scale(client, ready, db) -> None:
    assert (await register(client, "judge", task_types=["image_rating"], modalities=["image"])).status_code == 200
    task = await make(client)
    run = await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/judge"})
    assert run.status_code == 201, run.text
    batch = (await client.post(url("judge", "ada", "/claim"), json={})).json()
    assert batch["task"]["type"] == "image_rating" and batch["task"]["config"]["max"] == 5

    def made(row: int, payload: dict) -> dict:
        return {"split": "train", "row_index": row, "payload": payload, "confidence": 0.8}

    sent = await client.post(
        url("judge", "ada", "/results"),
        json={
            "lease": batch["lease"],
            "proposals": [
                made(0, {"value": 4}),
                made(1, {"value": 2}),
                made(2, {"value": 9}),
                made(3, {"label_id": "00000000-0000-0000-0000-000000000000"}),
            ],
        },
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["kept"] == 2 and len(sent.json()["rejected"]) == 2  # outside of the scale, and not a number
    assert (await db.scalars(select(Annotation))).all() == []  # a proposal is never an answer
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert page[0]["proposal"]["payload"]["value"] == 4
    kept = await rate(client, task, 4, proposal_id=page[0]["proposal"]["id"])
    assert kept.json()["origin"] == "model_accepted"
    changed = await rate(client, task, 5, row=1, proposal_id=page[1]["proposal"]["id"])
    assert changed.json()["origin"] == "model_edited"
    scores = {d.outcome: (d.edit_score, d.task_type) for d in await db.scalars(select(ProposalDecision))}
    assert scores == {
        "accepted": (0, "image_rating"),
        "edited": (0.75, "image_rating"),
    }  # 3 of the 4 points of the scale
