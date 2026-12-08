import pytest
from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from app.services import proposal_diff
from tests.routers.test_dataset_files import work as work
from tests.routers.test_preannotators import register, url
from tests.routers.test_timed_annotation import answer_url, make, sounds, videos

__all__ = ["sounds", "videos", "work"]

KINDS = [
    "audio_classification",
    "audio_caption",
    "audio_segments",
    "audio_transcription",
    "video_classification",
    "video_caption",
    "video_segments",
]


@pytest.fixture
async def listener(client):
    assert (await register(client, "ears", task_types=KINDS, modalities=["audio", "video"])).status_code == 200


async def start(client, task: dict):
    response = await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/ears"})
    assert response.status_code == 201, response.text


async def claim(client) -> dict:
    response = await client.post(url("ears", "ada", "/claim"), json={})
    assert response.status_code == 200, response.text
    return response.json()


async def send(client, lease: str, proposals: list[dict]):
    return await client.post(url("ears", "ada", "/results"), json={"lease": lease, "proposals": proposals})


def made(row: int, payload: dict, split: str = "train") -> dict:
    return {"split": split, "row_index": row, "payload": payload, "confidence": 0.8}


def stretch(label: str | None, start: float, end: float, **more) -> dict:
    return {"start": start, "end": end, "label_ids": [label] if label else [], **more}


async def test_the_claim_gives_the_sound_with_an_address_and_what_is_known_of_it(client, sounds, listener) -> None:
    task = await make(client, sounds, "audio_classification")
    await start(client, task)
    batch = await claim(client)
    item = batch["items"][0]
    assert batch["task"]["type"] == "audio_classification" and item["image"] is None
    assert item["media"]["url"] and item["media"]["path"].endswith(".wav") and item["media"]["duration_s"] == 2.5


async def test_segments_are_proposed_and_the_effort_is_by_overlap_in_time(client, sounds, listener, db) -> None:
    task = await make(client, sounds, "audio_segments")
    bird, noise = (label["id"] for label in task["labels"])
    await start(client, task)
    batch = await claim(client)
    kept = [stretch(bird, 0, 1)]
    sent = await send(
        client,
        batch["lease"],
        [made(0, {"regions": kept}), made(1, {"regions": [stretch(bird, 0, 1), stretch(noise, 1.5, 2.5)]})],
    )
    assert sent.status_code == 200 and sent.json()["kept"] == 2, sent.text
    assert (await db.scalars(select(Annotation))).all() == []
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert rows[0]["proposal"]["payload"]["regions"][0]["label_ids"] == [bird]
    ok = await client.put(
        answer_url(task, row=0), json={"regions": kept, "proposal_id": rows[0]["proposal"]["id"], "status": "submitted"}
    )
    assert ok.json()["origin"] == "model_accepted"
    # a stretch moved a little keeps its place, the other was dropped: one of two kept
    fixed = await client.put(
        answer_url(task, row=1),
        json={
            "regions": [stretch(bird, 0.1, 1.0)],
            "proposal_id": rows[1]["proposal"]["id"],
            "status": "submitted",
        },
    )
    assert fixed.json()["origin"] == "model_edited"
    scores = {d.outcome: d.edit_score for d in await db.scalars(select(ProposalDecision))}
    assert scores["accepted"] == 0 and scores["edited"] == pytest.approx(1 / 3)


async def test_a_transcription_counts_how_much_of_the_text_was_redone(client, sounds, listener, db) -> None:
    task = await make(client, sounds, "audio_transcription")
    await start(client, task)
    batch = await claim(client)
    sent = await send(client, batch["lease"], [made(0, {"regions": [stretch(None, 0, 2, text="hello wold")]})])
    assert sent.json()["kept"] == 1, sent.text
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    done = await client.put(
        answer_url(task),
        json={
            "regions": [stretch(None, 0, 2, text="hello world")],
            "proposal_id": rows[0]["proposal"]["id"],
            "status": "submitted",
        },
    )
    assert done.json()["origin"] == "model_edited"
    edit = (await db.scalars(select(ProposalDecision))).one().edit_score
    assert 0 < edit < 0.2


async def test_what_a_sound_may_not_be_proposed_fails_its_row_only(client, sounds, listener) -> None:
    task = await make(client, sounds, "audio_segments")
    bird = task["labels"][0]["id"]
    await start(client, task)
    batch = await claim(client)
    nobody = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    bad = [
        {"regions": []},  # nothing to say
        {"regions": [stretch(None, 0, 1)]},  # a segment without a label
        {"regions": [stretch(bird, 1, 1.01)]},  # shorter than 0.05 s
        {"regions": [stretch(nobody, 0, 1)]},  # not a label of the task
        {"label_id": bird},  # a label for a task of regions
    ]
    sent = (
        await send(
            client,
            batch["lease"],
            [made(0, {"regions": [stretch(bird, 0, 1)]})] + [made(i + 1, p) for i, p in enumerate(bad)],
        )
    ).json()
    assert sent["kept"] == 1 and len(sent["rejected"]) == len(bad), sent


async def test_a_region_beyond_the_sound_is_refused_when_a_person_validates_it(client, sounds, listener) -> None:
    task = await make(client, sounds, "audio_segments")
    bird = task["labels"][0]["id"]
    await start(client, task)
    batch = await claim(client)
    assert (await send(client, batch["lease"], [made(0, {"regions": [stretch(bird, 0, 9)]})])).json()["kept"] == 1
    rows = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    accepted = await client.post(f"/api/proposals/{rows[0]['proposal']['id']}/accept", json={})
    assert accepted.status_code == 422, accepted.text


async def test_videos_are_proposed_captions_and_labels(client, videos, listener) -> None:
    task = await make(client, videos, "video_caption")
    await start(client, task)
    batch = await claim(client)
    assert batch["items"][0]["media"]["path"] == "a.mp4"
    assert (await send(client, batch["lease"], [made(0, {"captions": ["a dog runs"]})])).json()["kept"] == 1
    clips = await make(client, videos, "video_classification", name="kinds")
    await start(client, clips)
    again = await claim(client)
    label = clips["labels"][0]["id"]
    assert (await send(client, again["lease"], [made(0, {"label_id": label})])).json()["kept"] == 1


def test_the_effort_of_regions() -> None:
    a = {"start": "0", "end": "1", "label_ids": ["x"]}
    assert proposal_diff.effort("audio_segments", {"regions": [a]}, {"regions": [a]}, None) == 0
    assert proposal_diff.effort("audio_segments", {"regions": [a]}, {"regions": []}, None) == 1
    other = {**a, "label_ids": ["y"]}
    assert proposal_diff.effort("audio_segments", {"regions": [a]}, {"regions": [other]}, None) == 1
