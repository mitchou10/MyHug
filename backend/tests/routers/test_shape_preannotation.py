import pytest
from sqlalchemy import select

from app.models import Annotation, ProposalDecision
from app.services import proposal_diff
from tests.routers.test_dataset_files import work as work
from tests.routers.test_image_annotation import answer_url, label, make
from tests.routers.test_image_annotation import ready as ready  # ada's images: 3 in train, 1 in test
from tests.routers.test_preannotators import register, url

__all__ = ["ready", "work"]

KINDS = ["image_detection", "image_segmentation", "image_polyline", "image_keypoints"]
BOX = [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]]
MOVED = [[0.12, 0.1], [0.52, 0.1], [0.52, 0.5], [0.12, 0.5]]  # shifted a little: still the same object
OTHER = [[0.6, 0.6], [0.9, 0.6], [0.9, 0.9], [0.6, 0.9]]


async def give(client, task: dict, **changes):
    return await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/shapes", **changes})


async def claim(client) -> dict:
    response = await client.post(url("shapes", "ada", "/claim"), json={})
    assert response.status_code == 200, response.text
    return response.json()


async def results(client, lease: str, proposals: list[dict]):
    return await client.post(url("shapes", "ada", "/results"), json={"lease": lease, "proposals": proposals})


def made(row: int, payload: dict, split: str = "train") -> dict:
    return {"split": split, "row_index": row, "payload": payload, "confidence": 0.9}


@pytest.fixture
async def shapes(client, ready):
    assert (await register(client, "shapes", task_types=KINDS, modalities=["image"])).status_code == 200


async def test_boxes_are_proposed_corrected_and_the_effort_is_by_overlap(client, ready, shapes, db) -> None:
    task = await make(client, name="boxes", type="image_detection")
    stop = label(task, "stop")
    assert (await give(client, task)).status_code == 201
    batch = await claim(client)
    assert batch["task"]["type"] == "image_detection" and batch["items"][0]["image"]["url"]
    box = {"label_id": stop, "points": BOX}
    sent = await results(
        client, batch["lease"], [made(0, {"objects": [box]}), made(1, {"objects": [box, {**box, "points": OTHER}]})]
    )
    assert sent.status_code == 200 and sent.json()["kept"] == 2, sent.text
    assert (await db.scalars(select(Annotation))).all() == []  # a proposal is never an answer
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert page[0]["proposal"]["payload"]["objects"][0]["points"] == BOX
    same = await client.put(answer_url(task, row=0), json={"objects": [box], "proposal_id": page[0]["proposal"]["id"]})
    assert same.json()["origin"] == "model_accepted"
    # a box that was moved a little and one that was removed: half of the shapes were kept
    fixed = await client.put(
        answer_url(task, row=1),
        json={"objects": [{"label_id": stop, "points": MOVED}], "proposal_id": page[1]["proposal"]["id"]},
    )
    assert fixed.json()["origin"] == "model_edited"
    scores = {d.outcome: d.edit_score for d in await db.scalars(select(ProposalDecision))}
    assert scores["accepted"] == 0 and scores["edited"] == pytest.approx(1 / 3)  # F = 2 * 0.5 * 1 / 1.5


async def test_a_shape_that_is_not_valid_fails_its_row_only(client, ready, shapes) -> None:
    task = await make(client, name="boxes", type="image_detection")
    stop = label(task, "stop")
    batch = await claim_after_giving(client, task)
    nobody = "0" * 8 + "-0000-0000-0000-" + "0" * 12
    bad = [
        {"objects": [{"label_id": stop, "points": [[0.1, 0.1], [0.5, 0.1]]}]},  # two points: not a polygon
        {"objects": [{"label_id": nobody, "points": BOX}]},  # not a label of the task
        {"label_id": stop},  # a label for a task of shapes
        {"objects": [{"label_id": stop, "points": BOX}], "keypoints": []},  # two kinds of answer
    ]
    good = [made(0, {"objects": [{"label_id": stop, "points": BOX}]}), made(1, {"objects": []})]  # none found: valid
    sent = (await results(client, batch["lease"], good + [made(i + 2, p) for i, p in enumerate(bad)])).json()
    assert sent["kept"] == 2 and sorted(r["index"] for r in sent["rejected"]) == [2, 3, 4, 5]
    # a point outside the image is not a shape: the whole call is refused, as for any malformed body
    outside = {"objects": [{"label_id": stop, "points": [[0.1, 0.1], [1.5, 0.1], [0.5, 0.5]]}]}
    assert (await results(client, batch["lease"], [made(0, outside)])).status_code == 422


async def claim_after_giving(client, task: dict) -> dict:
    assert (await give(client, task)).status_code == 201
    return await claim(client)


async def test_lines_use_their_own_task_and_a_box_task_limits_the_points(client, ready, shapes) -> None:
    lines = await make(client, name="roads", type="image_polyline")
    road = label(lines, "stop")
    batch = await claim_after_giving(client, lines)
    sent = await results(
        client,
        batch["lease"],
        [made(0, {"objects": [{"label_id": road, "points": [[0.1, 0.1], [0.9, 0.9]]}]})],
    )
    assert sent.json()["kept"] == 1
    page = (await client.get(f"/api/tasks/{lines['id']}/rows")).json()["rows"]
    moved = [[0.1, 0.12], [0.5, 0.5], [0.9, 0.92]]  # the same road, drawn with one more point
    answer = await client.put(
        answer_url(lines, row=0),
        json={"objects": [{"label_id": road, "points": moved}], "proposal_id": page[0]["proposal"]["id"]},
    )
    assert answer.json()["origin"] == "model_edited"


async def test_keypoints_are_proposed_by_instance_and_compared_by_distance(client, ready, shapes, db) -> None:
    task = await make(client, name="skeleton", type="image_keypoints", labels=[{"name": "head"}, {"name": "foot"}])
    head, foot = label(task, "head"), label(task, "foot")
    batch = await claim_after_giving(client, task)
    points = [
        {"instance": 0, "label_id": head, "x": 0.5, "y": 0.1, "occluded": False},
        {"instance": 0, "label_id": foot, "x": 0.5, "y": 0.9, "occluded": False},
    ]
    twice = [points[0], points[0]]  # the same point of the same instance twice
    sent = (
        await results(client, batch["lease"], [made(0, {"keypoints": points}), made(1, {"keypoints": twice})])
    ).json()
    assert sent["kept"] == 1 and [r["index"] for r in sent["rejected"]] == [1]
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    assert page[0]["proposal"]["payload"]["keypoints"] == points
    moved = [points[0], {**points[1], "y": 0.6}]  # the foot was far away: one point of two kept
    answer = await client.put(
        answer_url(task, row=0), json={"keypoints": moved, "proposal_id": page[0]["proposal"]["id"]}
    )
    assert answer.json()["origin"] == "model_edited"
    (decision,) = (await db.scalars(select(ProposalDecision))).all()
    assert decision.edit_score == 0.5 and decision.task_type == "image_keypoints"


def test_the_effort_of_shapes_is_told_by_overlap_distance_and_label() -> None:
    a = {"label_id": "a", "points": BOX}
    assert proposal_diff.effort("image_detection", {"objects": [a]}, {"objects": [a]}, None) == 0
    assert proposal_diff.effort("image_detection", {"objects": [a]}, {"objects": [{**a, "label_id": "b"}]}, None) == 1
    assert proposal_diff.effort("image_detection", {"objects": [a]}, {"objects": [{**a, "points": OTHER}]}, None) == 1
    assert 0 < proposal_diff.effort("image_detection", {"objects": [a]}, {"objects": []}, None) <= 1
    star = [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]]  # a polygon that is not a box
    moved = [[0.1, 0.1], [0.9, 0.1], [0.5, 0.88]]
    near = proposal_diff.effort(
        "image_segmentation", {"objects": [{**a, "points": star}]}, {"objects": [{**a, "points": moved}]}, None
    )
    assert 0 < near < 1e-3  # the shapes match (so nothing was redone) but they are not the same: never exactly 0
    road, drawn = [[0.1, 0.1], [0.9, 0.9]], [[0.1, 0.12], [0.5, 0.5], [0.9, 0.92]]
    line = {"label_id": "a", "points": road}
    assert (
        proposal_diff.effort("image_polyline", {"objects": [line]}, {"objects": [{**line, "points": drawn}]}, None)
        < 1e-3
    )
    far = {**line, "points": [[0.1, 0.9], [0.9, 0.1]]}
    assert proposal_diff.effort("image_polyline", {"objects": [line]}, {"objects": [far]}, None) == 1


async def test_a_proposal_of_shapes_kept_as_it_is_becomes_my_answer(client, ready, shapes, db) -> None:
    task = await make(client, name="boxes", type="image_detection")
    stop = label(task, "stop")
    batch = await claim_after_giving(client, task)
    sent = await results(client, batch["lease"], [made(0, {"objects": [{"label_id": stop, "points": BOX}]})])
    assert sent.json()["kept"] == 1
    page = (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
    kept = await client.post(f"/api/proposals/{page[0]['proposal']['id']}/accept", json={})
    assert kept.status_code == 200, kept.text
    assert kept.json()["origin"] == "model_accepted" and kept.json()["objects"][0]["points"] == BOX
    (decision,) = (await db.scalars(select(ProposalDecision))).all()
    assert (decision.outcome, decision.edit_score, decision.task_type) == ("accepted", 0, "image_detection")
