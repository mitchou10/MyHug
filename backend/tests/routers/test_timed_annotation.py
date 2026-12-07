import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Annotation, AnnotationCaption, AnnotationChoice
from tests.routers.test_dataset_files import part, push
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_datasets import create as create_dataset

CSV = b"time,v,w\n2026-01-01T00:00:00Z,1,2\n2026-01-01T01:00:00Z,3,4\n"


async def dataset(client: httpx2.AsyncClient, work, name: str, modality: str, *files: tuple) -> str:
    await create_dataset(client, name, modality=modality, visibility="private")
    address = f"/api/datasets/ada/{name}"
    await push(client, *files, address=address)
    await work()
    return f"{address}/tasks"


@pytest.fixture
async def sounds(client: httpx2.AsyncClient, login, work) -> str:
    login("u1", "ada")
    return await dataset(
        client,
        work,
        "birds",
        "audio",
        part("train/a.wav", b"RIFF-a", "audio/wav"),
        part("train/b.wav", b"RIFF-b", "audio/wav"),
        part("test/c.wav", b"RIFF-c", "audio/wav"),
        part("README.md", b"birds", "text/markdown"),
    )


@pytest.fixture
async def videos(client: httpx2.AsyncClient, login, work) -> str:
    login("u1", "ada")
    return await dataset(
        client, work, "clips", "video", part("a.mp4", b"video-a", "video/mp4"), part("b.mp4", b"video-b", "video/mp4")
    )


@pytest.fixture
async def series(client: httpx2.AsyncClient, login, work) -> str:
    login("u1", "ada")
    return await dataset(
        client,
        work,
        "stores",
        "timeseries",
        part("store-01/a12.csv", CSV),
        part("store-02/a13.csv", CSV),
        part("README.md", b"# x", "text/markdown"),
    )


async def make(client: httpx2.AsyncClient, tasks: str, type: str, **changes) -> dict:
    body: dict = {"name": "task", "type": type}
    if not type.endswith("_caption"):
        body["labels"] = [{"name": "bird"}, {"name": "noise"}]
    response = await client.post(tasks, json={**body, **changes})
    assert response.status_code == 201, response.text
    return response.json()


def answer_url(task: dict, split: str = "train", row: int = 0) -> str:
    return f"/api/tasks/{task['id']}/rows/{split}/{row}/annotation"


async def test_the_rows_of_a_task_on_sounds_are_the_sounds(client, sounds) -> None:
    task = await make(client, sounds, "audio_classification")
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()
    assert (page["split"], page["splits"], page["total"]) == ("train", ["train", "test"], 2)
    assert [r["media"]["path"] for r in page["rows"]] == ["train/a.wav", "train/b.wav"]
    media = page["rows"][0]["media"]
    assert media["url"] == "/api/datasets/ada/birds/files/train/a.wav?version=1&format=stream"
    assert (media["duration_s"], media["sample_rate"], media["channels"]) == (2.5, 44100, 1)
    assert media["peaks_url"] is None and media["proxy_url"] is None  # not made yet
    assert all(r["image"] is None and r["series"] is None for r in page["rows"])
    test = (await client.get(f"/api/tasks/{task['id']}/rows?split=test")).json()
    assert [r["media"]["path"] for r in test["rows"]] == ["test/c.wav"]


async def test_the_rows_of_a_task_on_videos_say_how_they_are_encoded(client, videos) -> None:
    task = await make(client, videos, "video_caption")
    media = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][1]["media"]
    assert media["path"] == "b.mp4"
    assert (media["fps"], media["width"], media["height"]) == (25.0, 640, 360)


async def test_the_rows_of_a_task_on_series_are_the_series(client, series) -> None:
    task = await make(client, series, "timeseries_classification")
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()
    assert page["total"] == 2
    first = page["rows"][0]["series"]
    assert (first["key"], first["points"]) == ("store-01/a12", 2)
    assert first["value_columns"] == ["v", "w"]
    assert page["rows"][0]["media"] is None


async def test_a_task_needs_the_dataset_of_its_modality(client, sounds, videos, series) -> None:
    for tasks, type in ((sounds, "video_classification"), (videos, "audio_caption"), (series, "audio_caption")):
        response = await client.post(tasks, json={"name": "x", "type": type, "labels": [{"name": "a"}]})
        assert response.status_code == 422
    for tasks, type in ((sounds, "image_classification"), (sounds, "classification")):
        response = await client.post(
            tasks, json={"name": "x", "type": type, "labels": [{"name": "a"}], "text_column": None}
        )
        assert response.status_code == 422
    response = await client.post(
        sounds, json={"name": "x", "type": "audio_classification", "labels": [{"name": "a"}], "text_column": "t"}
    )
    assert response.status_code == 422


async def test_the_labels_of_each_task_on_an_element(client, sounds) -> None:
    for type in ("audio_classification", "timeseries_classification"):
        response = await client.post(sounds, json={"name": type, "type": type, "labels": []})
        assert response.status_code == 422
    response = await client.post(sounds, json={"name": "c", "type": "audio_caption", "labels": [{"name": "a"}]})
    assert response.status_code == 422
    assert (await client.post(sounds, json={"name": "d", "type": "audio_caption"})).status_code == 201


async def test_one_label_per_sound_and_several_when_the_task_allows_them(client, sounds, db: AsyncSession) -> None:
    one = await make(client, sounds, "audio_classification", name="one")
    bird, noise = (x["id"] for x in one["labels"])
    response = await client.put(answer_url(one), json={"label_id": bird, "status": "submitted"})
    assert response.status_code == 200, response.text
    assert (await client.get(f"/api/tasks/{one['id']}/rows")).json()["rows"][0]["mine"]["label_id"] == bird
    two = await client.put(answer_url(one, row=1), json={"labels": [bird, noise], "status": "submitted"})
    assert two.status_code == 422

    many = await make(client, sounds, "audio_classification", name="many", multiple=True)
    bird, noise = (x["id"] for x in many["labels"])
    response = await client.put(answer_url(many), json={"labels": [bird, noise], "status": "submitted"})
    assert response.status_code == 200, response.text
    assert await db.scalar(select(func.count()).select_from(AnnotationChoice)) == 2
    assert (
        await client.post(sounds, json={"name": "no", "type": "audio_caption", "multiple": True})
    ).status_code == 422


async def test_a_video_or_a_series_is_described_with_captions(client, videos, series, db: AsyncSession) -> None:
    clip = await make(client, videos, "video_caption")
    response = await client.put(
        answer_url(clip, "train", 0), json={"captions": ["a dog runs", "a dog"], "status": "submitted"}
    )
    assert response.status_code == 200, response.text
    assert await db.scalar(select(func.count()).select_from(AnnotationCaption)) == 2
    store = await make(client, series, "timeseries_caption")
    response = await client.put(answer_url(store), json={"captions": ["a peak at noon"], "status": "submitted"})
    assert response.status_code == 200, response.text
    assert await db.scalar(select(func.count()).select_from(AnnotationCaption)) == 3
    assert (await client.put(answer_url(store), json={"label_id": None, "labels": ["x"]})).status_code == 422


async def test_progress_counts_the_elements_and_the_answers(client, sounds) -> None:
    task = await make(client, sounds, "audio_classification")
    bird = task["labels"][0]["id"]
    await client.put(answer_url(task), json={"label_id": bird, "status": "submitted"})
    progress = (await client.get(f"/api/tasks/{task['id']}/progress")).json()
    assert (progress["total"], progress["mine"], progress["answered_rows"]) == (3, 1, 1)


async def test_an_answer_beyond_the_elements_is_refused(client, sounds) -> None:
    task = await make(client, sounds, "audio_classification")
    bird = task["labels"][0]["id"]
    response = await client.put(answer_url(task, row=9), json={"label_id": bird, "status": "submitted"})
    assert response.status_code == 404


async def test_the_answer_remembers_the_content_it_saw(client, sounds, db: AsyncSession) -> None:
    task = await make(client, sounds, "audio_classification")
    bird = task["labels"][0]["id"]
    await client.put(answer_url(task), json={"label_id": bird, "status": "submitted"})
    answer = (await db.execute(select(Annotation))).scalar_one()
    assert answer.text_sha256 and answer.version_number == 1


async def test_a_sound_is_played_without_counting_a_download(client, sounds) -> None:
    before = (await client.get("/api/datasets/ada/birds")).json()["downloads"]
    played = await client.get("/api/datasets/ada/birds/files/train/a.wav?format=stream", follow_redirects=False)
    assert played.status_code == 302
    assert (await client.get("/api/datasets/ada/birds")).json()["downloads"] == before
    for kind in ("peaks", "proxy"):  # nothing is made without a worker
        missing = await client.get(f"/api/datasets/ada/birds/files/train/a.wav?format={kind}", follow_redirects=False)
        assert missing.status_code == 404
    assert (await client.get("/api/datasets/ada/birds/files/nope.wav?format=stream")).status_code == 404
