import httpx2
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ImageKeypoint, ImageObject
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_image_annotation import TASKS, answer_url, label, make
from tests.routers.test_image_annotation import ready as ready

SQUARE = [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]]
LABELS = [{"name": "stop"}, {"name": "yield"}]


async def shapes(client: httpx2.AsyncClient, type: str = "image_detection", **changes) -> dict:
    return await make(client, name=type, type=type, labels=LABELS, **changes)


# ---- the tasks


async def test_a_task_of_shapes_or_points_needs_labels(client, ready) -> None:
    for type in ("image_detection", "image_segmentation", "image_polyline", "image_keypoints"):
        assert (await client.post(TASKS, json={"name": type, "type": type})).status_code == 422, type
        task = await shapes(client, type)
        assert task["type"] == type


async def test_the_limit_of_points_is_a_choice_of_the_task(client, ready) -> None:
    assert (await shapes(client))["config"] == {"max_points": 500}
    assert (await shapes(client, "image_segmentation", max_points=12))["config"] == {"max_points": 12}
    for changes in ({"max_points": 2}, {"max_points": 5001}):
        assert (
            await client.post(TASKS, json={"name": "x", "type": "image_detection", "labels": LABELS, **changes})
        ).status_code == 422
    other = {"name": "y", "type": "image_classification", "labels": LABELS, "max_points": 10}
    assert (await client.post(TASKS, json=other)).status_code == 422


# ---- shapes


async def test_shapes_are_kept_as_drawn_and_given_back(client, ready, db: AsyncSession) -> None:
    task = await shapes(client)
    stop, yld = label(task, "stop"), label(task, "yield")
    triangle = [[0.6, 0.6], [0.9, 0.6], [0.75, 0.9]]
    body = {"objects": [{"label_id": stop, "points": SQUARE, "reason": " big "}, {"label_id": yld, "points": triangle}]}
    saved = await client.put(answer_url(task), json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["objects"] == [
        {"label_id": stop, "points": SQUARE, "reason": "big"},
        {"label_id": yld, "points": triangle, "reason": None},
    ]
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]["objects"] == saved.json()[
        "objects"
    ]
    # Sent again with one shape: the answer is replaced as a whole.
    again = await client.put(answer_url(task), json={"objects": [body["objects"][1]]})
    assert [o["label_id"] for o in again.json()["objects"]] == [yld]
    assert (await db.scalar(select(func.count()).select_from(ImageObject))) == 1


async def test_an_image_without_shapes_is_an_answer(client, ready) -> None:
    task = await shapes(client)
    saved = await client.put(answer_url(task), json={"objects": []})
    assert (saved.status_code, saved.json()["objects"], saved.json()["status"]) == (200, [], "submitted")


async def test_the_server_checks_the_geometry(client, ready) -> None:
    task = await shapes(client, max_points=5)
    stop = label(task, "stop")
    line = await shapes(client, "image_polyline")

    async def put(points, who=task, label_id=stop) -> int:
        return (
            await client.put(answer_url(who), json={"objects": [{"label_id": label_id, "points": points}]})
        ).status_code

    assert await put(SQUARE) == 200
    assert await put([[0.1, 0.1], [0.5, 0.5]]) == 422  # a polygon needs 3 points
    assert await put([[0.1, 0.1]] * 6) == 422  # more than the task allows
    assert await put([[0.1, 0.1], [1.2, 0.5], [0.5, 0.5]]) == 422  # outside of the image
    assert await put([[0.1, 0.1], [-0.1, 0.5], [0.5, 0.5]]) == 422
    assert await put([[0.1, 0.1], [0.5], [0.5, 0.5]]) == 422
    assert await put([[0.1, 0.1], [0.5, 0.5]], line, label(line, "stop")) == 200  # a line needs 2
    assert await put([[0.1, 0.1]], line, label(line, "stop")) == 422
    assert await put(SQUARE, label_id="00000000-0000-0000-0000-000000000000") == 422
    assert await put(SQUARE, label_id=label(line, "stop")) == 422  # the label of another task
    too_many = {"objects": [{"label_id": stop, "points": SQUARE}] * 501}
    assert (await client.put(answer_url(task), json=too_many)).status_code == 422


async def test_an_answer_of_shapes_holds_only_shapes(client, ready) -> None:
    task = await shapes(client)
    stop = label(task, "stop")
    for body in ({"label_id": stop}, {"labels": [stop]}, {"captions": ["x"]}, {"pairs": [{"question": "q"}]}):
        assert (await client.put(answer_url(task), json=body)).status_code == 422, body
    assert (await client.put(answer_url(task), json={"keypoints": []})).status_code == 422
    classify = await make(client)
    assert (
        await client.put(answer_url(classify), json={"label_id": label(classify, "stop"), "objects": []})
    ).status_code == 422


async def test_the_labels_of_shapes_are_counted_in_the_progress(client, ready) -> None:
    task = await shapes(client)
    stop = label(task, "stop")
    await client.put(answer_url(task), json={"objects": [{"label_id": stop, "points": SQUARE}] * 2})
    usage = (await client.get(f"/api/tasks/{task['id']}/progress")).json()["by_label"]
    assert usage == [{"label_id": stop, "answers": 1}]  # an answer counts once, however many shapes it has


# ---- keypoints


async def test_keypoints_of_several_instances(client, ready, db: AsyncSession) -> None:
    task = await make(client, name="skeleton", type="image_keypoints", labels=[{"name": "head"}, {"name": "foot"}])
    head, foot = label(task, "head"), label(task, "foot")
    points = [
        {"instance": 0, "label_id": head, "x": 0.5, "y": 0.1},
        {"instance": 0, "label_id": foot, "x": 0.5, "y": 0.9, "occluded": True},
        {"instance": 1, "label_id": head, "x": 0.2, "y": 0.2},
    ]
    saved = await client.put(answer_url(task), json={"keypoints": points})
    assert saved.status_code == 200, saved.text
    assert saved.json()["keypoints"] == [
        {"occluded": False, **points[0]},
        {"occluded": True, **points[1]},
        {"occluded": False, **points[2]},
    ]
    assert (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"][0]["mine"]["keypoints"] == saved.json()[
        "keypoints"
    ]
    assert (await client.put(answer_url(task), json={"keypoints": points[:1]})).status_code == 200
    assert (await db.scalar(select(func.count()).select_from(ImageKeypoint))) == 1


async def test_the_server_checks_the_points(client, ready) -> None:
    task = await make(client, name="skeleton", type="image_keypoints", labels=[{"name": "head"}])
    head = label(task, "head")
    point = {"instance": 0, "label_id": head, "x": 0.5, "y": 0.5}

    async def put(*points: dict) -> int:
        return (await client.put(answer_url(task), json={"keypoints": list(points)})).status_code

    assert await put(point) == 200
    assert await put(point, point) == 422  # a point once per instance
    assert await put({**point, "x": 1.5}) == 422
    assert await put({**point, "y": -0.5}) == 422
    assert await put({**point, "instance": -1}) == 422
    assert await put({**point, "instance": 100}) == 422
    assert await put({**point, "label_id": "00000000-0000-0000-0000-000000000000"}) == 422
    assert (await client.put(answer_url(task), json={"objects": []})).status_code == 422
    assert (await client.put(answer_url(task), json={"label_id": head})).status_code == 422
