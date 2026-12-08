import pytest
from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from tests.routers.test_dataset_files import work as work
from tests.routers.test_preannotators import register, url
from tests.routers.test_timed_annotation import answer_url, make, series

__all__ = ["series", "work"]

KINDS = ["timeseries_classification", "timeseries_caption", "timeseries_segments"]


@pytest.fixture
async def forecaster(client):
    assert (await register(client, "chronos", task_types=KINDS, modalities=["timeseries"])).status_code == 200


async def start(client, task: dict):
    response = await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/chronos"})
    assert response.status_code == 201, response.text


async def claim(client) -> dict:
    return (await client.post(url("chronos", "ada", "/claim"), json={})).json()


async def send(client, lease: str, proposals: list[dict]):
    return await client.post(url("chronos", "ada", "/results"), json={"lease": lease, "proposals": proposals})


def made(row: int, payload: dict) -> dict:
    return {"split": "train", "row_index": row, "payload": payload, "confidence": 0.7}


async def test_the_claim_gives_the_file_of_the_series_and_what_is_known_of_it(client, series, forecaster) -> None:
    task = await make(client, series, "timeseries_classification")
    await start(client, task)
    batch = await claim(client)
    item = batch["items"][0]
    assert batch["task"]["type"] == "timeseries_classification" and item["image"] is None and item["media"] is None
    got = item["series"]
    assert got["url"] and got["path"].endswith(".csv") and got["points"] == 2
    assert got["key"].startswith("store-") and len(got["value_columns"]) == 2


async def test_segments_of_a_series_are_in_points_and_checked(client, series, forecaster, db) -> None:
    task = await make(client, series, "timeseries_segments")
    odd = task["labels"][0]["id"]
    await start(client, task)
    batch = await claim(client)
    bad = [
        {"regions": [{"start": 0, "end": 0.5, "label_ids": [odd]}]},  # shorter than one point
        {"regions": [{"start": 0, "end": 1, "label_ids": []}]},  # a segment has a label
        {"regions": [{"start": 0, "end": 1, "label_ids": [odd], "text": "x"}]},  # only a transcription has text
    ]
    good = made(0, {"regions": [{"start": 0, "end": 1, "label_ids": [odd]}]})
    sent = (await send(client, batch["lease"], [good] + [made(i + 1, p) for i, p in enumerate(bad)])).json()
    assert sent["kept"] == 1 and len(sent["rejected"]) == len(bad), sent
    assert (await db.scalars(select(Annotation))).all() == []
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    done = await client.put(
        answer_url(task),
        json={
            "regions": [{"start": 0, "end": 1, "label_ids": [odd]}],
            "proposal_id": rows[0]["proposal"]["id"],
            "status": "submitted",
        },
    )
    assert done.json()["origin"] == "model_accepted"
    assert (await db.scalars(select(ProposalDecision))).one().outcome == "accepted"


async def test_a_segment_beyond_the_last_point_is_refused_when_a_person_validates_it(
    client, series, forecaster
) -> None:
    task = await make(client, series, "timeseries_segments")
    odd = task["labels"][0]["id"]
    await start(client, task)
    batch = await claim(client)
    assert (
        await send(client, batch["lease"], [made(0, {"regions": [{"start": 0, "end": 5, "label_ids": [odd]}]})])
    ).json()["kept"] == 1
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert (await client.post(f"/api/proposals/{rows[0]['proposal']['id']}/accept", json={})).status_code == 422


async def test_a_label_and_a_description_of_a_series_are_proposed(client, series, forecaster, db) -> None:
    kinds = await make(client, series, "timeseries_classification")
    await start(client, kinds)
    batch = await claim(client)
    assert (await send(client, batch["lease"], [made(0, {"label_id": kinds["labels"][0]["id"]})])).json()["kept"] == 1
    rows = (await client.get(f"/api/tasks/{kinds['id']}/rows")).json()["rows"]
    accepted = await client.post(f"/api/proposals/{rows[0]['proposal']['id']}/accept", json={})
    assert accepted.status_code == 200 and accepted.json().get("origin") == "model_accepted", accepted.text
    words = await make(client, series, "timeseries_caption", name="words")
    await start(client, words)
    again = await claim(client)
    assert (await send(client, again["lease"], [made(0, {"captions": ["a flat store"]})])).json()["kept"] == 1
