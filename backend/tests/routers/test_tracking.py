import httpx2
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AnnotationTrack, TrackKeyframe
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_regions import make
from tests.routers.test_timed_annotation import answer_url
from tests.routers.test_timed_annotation import sounds as sounds
from tests.routers.test_timed_annotation import videos as videos

LABELS = [{"name": "cup"}, {"name": "hand"}]


def key(t: float, box=(0.1, 0.2, 0.3, 0.4), outside: bool = False) -> dict:
    return {"t": t, "box": list(box), "outside": outside}


def track(label: str, *keyframes: dict, **changes) -> dict:
    return {"label_id": label, "keyframes": list(keyframes), **changes}


async def put(client: httpx2.AsyncClient, task: dict, tracks: list[dict], row: int = 0, **changes):
    return await client.put(answer_url(task, row=row), json={"tracks": tracks, "status": "submitted", **changes})


async def follow(client: httpx2.AsyncClient, videos: str) -> dict:
    return await make(client, videos, "video_tracking", labels=LABELS)


async def test_the_objects_followed_in_a_video_are_kept_with_their_keyframes_in_order(client, videos) -> None:
    task = await follow(client, videos)
    assert task["config"] == {}
    cup, hand = (x["id"] for x in task["labels"])
    sent = [
        track(
            hand, key(1.0, (0.5, 0.5, 0.9, 0.9)), key(0.0, (0.4, 0.4, 0.8, 0.8)), key(2.0, outside=True), reason="left"
        ),
        track(cup, key(0.5)),
    ]
    response = await put(client, task, sent)
    assert response.status_code == 200, response.text
    got = response.json()["tracks"]
    assert [(t["label_id"], [k["t"] for k in t["keyframes"]]) for t in got] == [(hand, [0.0, 1.0, 2.0]), (cup, [0.5])]
    assert got[0]["reason"] == "left"
    assert got[0]["keyframes"][2] == {"t": 2.0, "box": [0.1, 0.2, 0.3, 0.4], "outside": True}
    assert got[0]["keyframes"][0]["box"] == [0.4, 0.4, 0.8, 0.8]
    mine = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]
    assert mine["tracks"] == got
    # sending them again replaces them
    again = await put(client, task, [track(cup, key(0.25))])
    assert [len(t["keyframes"]) for t in again.json()["tracks"]] == [1]


async def test_a_track_is_checked_against_the_video_and_the_task(client, videos, db: AsyncSession) -> None:
    task = await follow(client, videos)  # the videos last 2.5 s
    cup = task["labels"][0]["id"]
    nothing = "00000000-0000-0000-0000-000000000000"
    for bad in (
        track(cup),  # no keyframe
        track(cup, key(1.0, outside=True)),  # the object is never seen
        track(cup, key(1.0), key(1.0)),  # two keyframes at a time
        track(cup, key(2.6)),  # after the end of the video
        track(cup, key(0.0, (0.5, 0.2, 0.5, 0.4))),  # no width
        track(cup, key(0.0, (0.1, 0.4, 0.3, 0.2))),  # upside down
        track(cup, key(0.0, (0.1, 0.2, 0.3, 1.2))),  # out of the frame
        track(nothing, key(0.0)),  # not a label of the task
    ):
        response = await put(client, task, [bad])
        assert response.status_code in (404, 422), (bad, response.text)
    assert await db.scalar(select(func.count()).select_from(AnnotationTrack)) == 0
    assert await db.scalar(select(func.count()).select_from(TrackKeyframe)) == 0
    assert (await put(client, task, [track(cup, key(2.5))])).status_code == 200  # up to the end
    assert (await put(client, task, [track(cup, key(0))], row=9)).status_code == 404
    for wrong in ({"regions": []}, {"label_id": cup}, {"captions": ["a"]}):
        assert (await client.put(answer_url(task), json={**wrong, "status": "submitted"})).status_code == 422


async def test_an_answer_with_no_object_is_a_video_where_nothing_was_seen(client, videos, db: AsyncSession) -> None:
    task = await follow(client, videos)
    cup = task["labels"][0]["id"]
    await put(client, task, [track(cup, key(0.0))])
    emptied = await put(client, task, [])
    assert emptied.status_code == 200 and emptied.json()["tracks"] == []
    assert await db.scalar(select(func.count()).select_from(TrackKeyframe)) == 0


async def test_tracks_are_only_for_a_task_of_tracking(client, videos, sounds) -> None:
    clips = await make(client, videos, "video_segments")
    cup = clips["labels"][0]["id"]
    assert (await put(client, clips, [track(cup, key(0.0))])).status_code == 422
    assert (
        await client.post("/api/datasets/ada/clips/tasks", json={"name": "t", "type": "video_tracking"})
    ).status_code == 422  # needs labels


async def test_the_use_of_a_label_counts_the_answers_that_follow_it_and_leaves_with_them(client, videos, db) -> None:
    task = await follow(client, videos)
    cup, hand = (x["id"] for x in task["labels"])
    await put(client, task, [track(cup, key(0.0)), track(cup, key(1.0))])
    await put(client, task, [track(cup, key(0.0))], row=1)
    progress = (await client.get(f"/api/tasks/{task['id']}/progress")).json()
    assert {x["label_id"]: x["answers"] for x in progress["by_label"]} == {cup: 2}
    assert (await client.delete(answer_url(task, row=0))).status_code == 204
    assert await db.scalar(select(func.count()).select_from(AnnotationTrack)) == 1
    assert await db.scalar(select(func.count()).select_from(TrackKeyframe)) == 1
    assert (await client.delete(f"/api/tasks/{task['id']}")).status_code == 204
    assert await db.scalar(select(func.count()).select_from(AnnotationTrack)) == 0


def export_url(task: dict, **query: str) -> str:
    return f"/api/tasks/{task['id']}/export" + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")


async def test_the_objects_followed_go_to_mot_image_by_image_in_pixels(client, videos) -> None:
    task = await follow(client, videos)  # the videos are 25 images per second, 640 x 360, 2.5 s long
    cup, hand = (x["id"] for x in task["labels"])
    sent = [
        track(hand, key(0.0, (0.0, 0.0, 0.5, 0.5)), key(1.0, (0.5, 0.0, 1.0, 0.5)), key(2.0, outside=True)),
        track(cup, key(2.0, (0.25, 0.25, 0.75, 0.75))),
    ]
    assert (await put(client, task, sent)).status_code == 200
    made = await client.get(export_url(task))
    assert made.status_code == 200 and made.headers["content-type"] == "application/zip"
    import io
    import zipfile

    archive = zipfile.ZipFile(io.BytesIO(made.content))
    assert set(archive.namelist()) == {"task/labels.txt", "task/a/gt/gt.txt"}  # b was not answered
    assert archive.read("task/labels.txt").decode() == "1 cup\n2 hand\n"
    lines = archive.read("task/a/gt/gt.txt").decode().splitlines()
    assert lines[0] == "1,1,0.00,0.00,320.00,180.00,1,2,1"  # the hand, on the first image
    assert "26,1,320.00,0.00,320.00,180.00,1,2,1" in lines  # the keyframe at 1 s
    assert "13,1,153.60,0.00,320.00,180.00,1,2,1" in lines  # halfway at 0.48 s
    assert [x for x in lines if x.startswith("51,1,")] == []  # outside from 2 s on
    assert "51,2,160.00,90.00,320.00,180.00,1,1,1" in lines  # the cup, seen from the image at 2 s
    assert lines[-1].startswith("62,2,")  # to the end of the video
    assert [int(x.split(",")[0]) for x in lines] == sorted(int(x.split(",")[0]) for x in lines)


async def test_the_keyframes_go_to_csv_or_json_as_they_were_given(client, videos) -> None:
    task = await follow(client, videos)
    cup = task["labels"][0]["id"]
    await put(client, task, [track(cup, key(0.5, (0.1, 0.2, 0.3, 0.4)), key(1.5, outside=True))])
    csv = await client.get(export_url(task, format="csv"))
    assert csv.text.splitlines() == [
        "file,split,track,label,t,x1,y1,x2,y2,outside",
        "a.mp4,train,1,cup,0.5,0.1,0.2,0.3,0.4,0",
        "a.mp4,train,1,cup,1.5,0.1,0.2,0.3,0.4,1",
    ]
    data = (await client.get(export_url(task, format="json"))).json()
    assert data[0]["tracks"][0]["keyframes"][1] == {"t": 1.5, "box": [0.1, 0.2, 0.3, 0.4], "outside": True}
    assert (await client.get(export_url(task, format="yolo"))).status_code == 422
    assert (await client.get(export_url(task, consensus="true"))).status_code == 422
