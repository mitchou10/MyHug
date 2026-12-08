import httpx2
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AnnotationRegion
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_timed_annotation import answer_url
from tests.routers.test_timed_annotation import series as series
from tests.routers.test_timed_annotation import sounds as sounds
from tests.routers.test_timed_annotation import videos as videos

LABELS = [{"name": "bird"}, {"name": "noise"}]


async def make(client: httpx2.AsyncClient, tasks: str, type: str, **changes) -> dict:
    body: dict = {"name": "task", "type": type, "labels": LABELS}
    response = await client.post(tasks, json={**body, **changes})
    assert response.status_code == 201, response.text
    return response.json()


def region(label: str | None, start: float = 0.5, end: float = 1.5, **changes) -> dict:
    return {"start": start, "end": end, "label_ids": [label] if label else [], **changes}


async def put(client: httpx2.AsyncClient, task: dict, regions: list[dict], row: int = 0, **changes):
    return await client.put(answer_url(task, row=row), json={"regions": regions, "status": "submitted", **changes})


async def test_segments_of_a_sound_are_kept_in_order_with_their_label_and_track(client, sounds) -> None:
    task = await make(client, sounds, "audio_segments", tracks=["voice", "background"])
    assert task["config"] == {"tracks": ["voice", "background"]}
    bird, noise = (x["id"] for x in task["labels"])
    sent = [region(noise, 1.0, 2.0, track=1, reason="wind"), region(bird, 0.25, 0.75)]
    response = await put(client, task, sent)
    assert response.status_code == 200, response.text
    got = response.json()["regions"]
    assert [(r["start"], r["end"], r["track"], r["label_ids"]) for r in got] == [
        (1.0, 2.0, 1, [noise]),
        (0.25, 0.75, 0, [bird]),
    ]
    assert got[0]["reason"] == "wind"
    mine = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]
    assert mine["regions"] == got
    # sending them again replaces them
    again = await put(client, task, [region(bird, 0.1, 0.2)])
    assert [r["start"] for r in again.json()["regions"]] == [0.1]


async def test_regions_may_overlap_even_on_a_track(client, sounds) -> None:
    task = await make(client, sounds, "audio_segments")
    bird = task["labels"][0]["id"]
    assert (await put(client, task, [region(bird, 0, 1), region(bird, 0.5, 1.5)])).status_code == 200


async def test_a_region_is_checked_against_the_element_and_the_task(client, sounds, db: AsyncSession) -> None:
    task = await make(client, sounds, "audio_segments")  # the sounds last 2.5 s
    bird = task["labels"][0]["id"]
    for bad in (
        region(bird, 1, 1),  # nothing in it
        region(bird, 2, 1),  # backwards
        region(bird, 1, 1.01),  # shorter than 0.05 s
        region(bird, 1, 3),  # beyond the sound
        region(bird, 0, 1, track=1),  # the task has one track
        region(bird, 0, 1, text="hello"),  # only a transcription has text
        {**region(bird, 0, 1), "label_ids": [bird, bird[:-1] + "0"]},  # one label
        region("00000000-0000-0000-0000-000000000000", 0, 1),  # not a label of the task
    ):
        response = await put(client, task, [bad])
        assert response.status_code in (404, 422), (bad, response.text)
    assert await db.scalar(select(func.count()).select_from(AnnotationRegion)) == 0
    assert (await put(client, task, [region(bird, 0, 2.5)])).status_code == 200  # up to the end
    assert (await put(client, task, [region(bird, 0, 1)], row=9)).status_code == 404
    wrong = await client.put(answer_url(task), json={"label_id": bird, "status": "submitted"})
    assert wrong.status_code == 422


async def test_a_region_with_nothing_to_say_is_left_out(client, sounds) -> None:
    task = await make(client, sounds, "audio_segments")
    bird = task["labels"][0]["id"]
    got = (await put(client, task, [region(None, 0, 1), region(bird, 1, 2)])).json()["regions"]
    assert [r["start"] for r in got] == [1.0]


async def test_a_transcription_keeps_the_text_and_the_speaker(client, sounds) -> None:
    task = await make(client, sounds, "audio_transcription", labels=[{"name": "agent"}, {"name": "customer"}])
    agent = task["labels"][0]["id"]
    response = await put(client, task, [region(agent, 0, 1, text="  hello  "), region(None, 1, 2, text="hi")])
    assert response.status_code == 200, response.text
    assert [(r["text"], r["label_ids"]) for r in response.json()["regions"]] == [("hello", [agent]), ("hi", [])]
    got = (await put(client, task, [region(None, 0, 1)])).json()["regions"]  # neither a text nor a speaker
    assert got == []
    free = await make(client, sounds, "audio_transcription", name="no speakers", labels=[])
    assert (await put(client, free, [region(None, 0, 1, text="words")])).status_code == 200


async def test_video_and_series_segments(client, videos, series) -> None:
    clip = await make(client, videos, "video_segments")
    shot = clip["labels"][0]["id"]
    assert (await put(client, clip, [region(shot, 0, 2.5)])).status_code == 200
    assert (await put(client, clip, [region(shot, 0, 2.6)])).status_code == 422
    store = await make(client, series, "timeseries_segments")  # two points: the last one is the place 1
    spike = store["labels"][0]["id"]
    assert (await put(client, store, [region(spike, 0, 1)])).status_code == 200
    assert (await put(client, store, [region(spike, 0, 2)])).status_code == 422
    assert (await put(client, store, [region(spike, 0, 0.5)])).status_code == 422  # a point at least


async def test_the_tracks_of_a_task_can_change_and_the_regions_of_a_removed_track_move(client, sounds) -> None:
    task = await make(client, sounds, "audio_segments", tracks=["a", "b", "c"])
    bird = task["labels"][0]["id"]
    await put(client, task, [region(bird, 0, 1, track=2), region(bird, 1, 2, track=1)])
    patched = await client.patch(f"/api/tasks/{task['id']}", json={"tracks": ["a", "b"]})
    assert patched.status_code == 200 and patched.json()["config"]["tracks"] == ["a", "b"]
    mine = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]
    assert [r["track"] for r in mine["regions"]] == [0, 1]
    assert (await client.patch(f"/api/tasks/{task['id']}", json={"tracks": ["a", "A"]})).status_code == 422
    assert (await client.patch(f"/api/tasks/{task['id']}", json={"tracks": []})).status_code == 422


async def test_only_a_task_of_regions_has_tracks_and_regions(client, sounds) -> None:
    for type in ("audio_classification", "audio_caption"):
        response = await client.post(sounds, json={"name": type, "type": type, "labels": LABELS, "tracks": ["a"]})
        assert response.status_code == 422
    plain = await make(client, sounds, "audio_classification")
    assert (await put(client, plain, [region(plain["labels"][0]["id"])])).status_code == 422
    nolabels = await client.post(sounds, json={"name": "x", "type": "audio_segments", "labels": []})
    assert nolabels.status_code == 422
    kind = await client.post(sounds, json={"name": "y", "type": "audio_segments", "labels": LABELS, "multiple": True})
    assert kind.status_code == 422


async def test_the_labels_used_by_regions_are_counted_and_taking_back_removes_them(client, sounds, db) -> None:
    task = await make(client, sounds, "audio_segments")
    bird, noise = (x["id"] for x in task["labels"])
    await put(client, task, [region(bird, 0, 1), region(bird, 1, 2)])
    await put(client, task, [region(noise, 0, 1)], row=1)
    usage = (await client.get(f"/api/tasks/{task['id']}/progress")).json()["by_label"]
    assert {x["label_id"]: x["answers"] for x in usage} == {bird: 1, noise: 1}
    assert (await client.delete(answer_url(task))).status_code == 204
    assert await db.scalar(select(func.count()).select_from(AnnotationRegion)) == 1


async def test_a_task_goes_with_the_regions_of_its_answers(client, sounds, db: AsyncSession) -> None:
    task = await make(client, sounds, "audio_segments")
    await put(client, task, [region(task["labels"][0]["id"], 0, 1)])
    assert (await client.delete(f"/api/tasks/{task['id']}")).status_code == 204
    assert await db.scalar(select(func.count()).select_from(AnnotationRegion)) == 0
