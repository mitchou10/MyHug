import pytest
from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from app.services import proposal_diff
from tests.routers.test_dataset_files import work as work
from tests.routers.test_preannotators import register, url
from tests.routers.test_timed_annotation import answer_url, make, videos

__all__ = ["videos", "work"]


@pytest.fixture
async def tracker(client):
    assert (await register(client, "tracker", task_types=["video_tracking"], modalities=["video"])).status_code == 200


def frame(t: float, box: list[float], outside: bool = False) -> dict:
    return {"t": t, "box": box, "outside": outside}


def track(label: str, *frames: dict) -> dict:
    return {"label_id": label, "keyframes": list(frames)}


A = [0.1, 0.1, 0.4, 0.4]
B = [0.5, 0.5, 0.9, 0.9]


def made(row: int, tracks: list[dict]) -> dict:
    return {"split": "train", "row_index": row, "payload": {"tracks": tracks}, "confidence": 0.8}


async def test_tracks_are_proposed_corrected_and_the_effort_is_by_overlap(client, videos, tracker, db) -> None:
    task = await make(client, videos, "video_tracking")
    car = task["labels"][0]["id"]
    assert (
        await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/tracker"})
    ).status_code == 201
    batch = (await client.post(url("tracker", "ada", "/claim"), json={})).json()
    assert batch["task"]["type"] == "video_tracking" and batch["items"][0]["media"]["url"]
    followed = track(car, frame(0, A), frame(1, B))
    sent = await client.post(
        url("tracker", "ada", "/results"),
        json={
            "lease": batch["lease"],
            "proposals": [made(0, [followed]), made(1, [followed, track(car, frame(0, B), frame(1, A))])],
        },
    )
    assert sent.status_code == 200 and sent.json()["kept"] == 2, sent.text
    assert (await db.scalars(select(Annotation))).all() == []
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert rows[0]["proposal"]["payload"]["tracks"][0]["keyframes"][1]["box"] == B
    ok = await client.put(
        answer_url(task, row=0),
        json={"tracks": [followed], "proposal_id": rows[0]["proposal"]["id"], "status": "submitted"},
    )
    assert ok.json()["origin"] == "model_accepted"
    # one object dropped, the other moved a little: one of two kept
    fixed = await client.put(
        answer_url(task, row=1),
        json={
            "tracks": [track(car, frame(0, [0.12, 0.1, 0.42, 0.4]), frame(1, B))],
            "proposal_id": rows[1]["proposal"]["id"],
            "status": "submitted",
        },
    )
    assert fixed.json()["origin"] == "model_edited"
    scores = {d.outcome: d.edit_score for d in await db.scalars(select(ProposalDecision))}
    assert scores["accepted"] == 0 and scores["edited"] == pytest.approx(1 / 3)


async def test_a_track_that_is_not_valid_fails_its_row_only(client, videos, tracker) -> None:
    task = await make(client, videos, "video_tracking")
    car = task["labels"][0]["id"]
    await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/tracker"})
    batch = (await client.post(url("tracker", "ada", "/claim"), json={})).json()
    nobody = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    bad = [
        [],  # nothing followed
        [track(car, frame(0, [0.5, 0.5, 0.2, 0.2]))],  # a box turned round
        [track(car, frame(0, A, outside=True))],  # never seen
        [track(nobody, frame(0, A))],  # not a label of the task
        [track(car, frame(0, A), frame(0, B))],  # two keyframes at a time
    ]
    sent = await client.post(
        url("tracker", "ada", "/results"),
        json={
            "lease": batch["lease"],
            "proposals": [made(0, [track(car, frame(0, A))])] + [made(i + 1, t) for i, t in enumerate(bad)],
        },
    )
    body = sent.json()
    assert body["kept"] == 1 and len(body["rejected"]) == len(bad), body


def test_the_effort_of_tracks() -> None:
    a = {"label_id": "x", "keyframes": [{"t": "0", "box": [0, 0, 0.5, 0.5], "outside": False}]}
    left = {
        "label_id": "x",
        "keyframes": [
            {"t": "0", "box": [0, 0, 0.5, 0.5], "outside": False},
            {"t": "1", "box": [0, 0, 0.5, 0.5], "outside": True},
        ],
    }
    far = {"label_id": "x", "keyframes": [{"t": "0", "box": [0.6, 0.6, 1, 1], "outside": False}]}
    assert proposal_diff.effort("video_tracking", {"tracks": [a]}, {"tracks": [a]}, None) == 0
    assert proposal_diff.effort("video_tracking", {"tracks": [a]}, {"tracks": [far]}, None) == 1
    assert (
        0 < proposal_diff.effort("video_tracking", {"tracks": [a]}, {"tracks": [left]}, None) < 1
    )  # it left the frame
