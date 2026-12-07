import io
import json
import zipfile

import httpx2
import pyarrow.parquet as pq

from tests.routers.test_dataset_files import part, push
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_datasets import share
from tests.routers.test_image_annotation import DATASET, answer_url, label, make
from tests.routers.test_image_annotation import ready as ready
from tests.services.test_image_size import png

SQUARE = [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]


def export_url(task: dict, **query: str) -> str:
    return f"/api/tasks/{task['id']}/export" + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")


async def test_a_classification_goes_to_a_parquet_file_by_default(client, ready) -> None:
    task = await make(client)
    await client.put(answer_url(task, row=0), json={"label_id": label(task, "stop")})
    await client.put(answer_url(task, row=2), json={"label_id": label(task, "yield")})
    await client.put(answer_url(task, row=1), json={"label_id": label(task, "yield"), "status": "draft"})  # a draft
    made = await client.get(export_url(task))
    assert made.status_code == 200, made.text
    assert made.headers["content-type"] == "application/vnd.apache.parquet"
    assert 'filename="kind.parquet"' in made.headers["content-disposition"]
    table = pq.read_table(io.BytesIO(made.content)).to_pydict()
    assert (table["path"], table["label"]) == (["train/a.png", "train/c.png"], ["stop", "yield"])
    lines = (await client.get(export_url(task, format="jsonl"))).text.splitlines()
    assert [json.loads(x) for x in lines] == [
        {"image": "train/a.png", "label": "stop"},
        {"image": "train/c.png", "label": "yield"},
    ]


async def test_a_detection_goes_to_coco_in_pixels_or_to_a_zip(client, ready) -> None:
    task = await make(client, name="d", type="image_detection", labels=[{"name": "stop"}, {"name": "yield"}])
    shape = {"label_id": label(task, "yield"), "points": SQUARE}
    await client.put(answer_url(task, row=0), json={"objects": [shape]})
    await client.put(answer_url(task, row=1), json={"objects": []})
    coco = (await client.get(export_url(task, format="coco"))).json()
    assert [(i["file_name"], i["width"], i["height"]) for i in coco["images"]] == [
        ("train/a.png", 640, 480),
        ("train/b.jpg", 320, 200),
    ]
    [annotation] = coco["annotations"]
    assert (annotation["category_id"], annotation["bbox"]) == (2, [160, 120, 320, 240])
    archive = zipfile.ZipFile(io.BytesIO((await client.get(export_url(task, format="yolo"))).content))
    assert sorted(archive.namelist()) == ["d/classes.txt", "d/labels/train/a.txt", "d/labels/train/b.txt"]
    assert archive.read("d/labels/train/a.txt") == b"1 0.500000 0.500000 0.500000 0.500000\n"
    voc = zipfile.ZipFile(io.BytesIO((await client.get(export_url(task, format="voc"))).content))
    assert "<xmin>160</xmin>" in voc.read("d/Annotations/train/a.xml").decode()


async def test_masks_lines_and_keypoints(client, ready) -> None:
    labels = [{"name": "sign"}]
    region = await make(client, name="r", type="image_segmentation", labels=labels)
    await client.put(
        answer_url(region, row=2),
        json={"objects": [{"label_id": label(region, "sign"), "points": [[0, 0], [1, 0], [1, 1]]}]},
    )
    masks = zipfile.ZipFile(io.BytesIO((await client.get(export_url(region, format="masks"))).content))
    assert sorted(masks.namelist()) == ["r/classes.txt", "r/masks/train/c.png"]
    assert masks.read("r/masks/train/c.png")[:8] == b"\x89PNG\r\n\x1a\n"
    line = await make(client, name="l", type="image_polyline", labels=labels)
    await client.put(
        answer_url(line), json={"objects": [{"label_id": label(line, "sign"), "points": [[0, 0], [0.5, 0.5]]}]}
    )
    feature = (await client.get(export_url(line))).json()["features"][0]
    assert feature["geometry"]["coordinates"] == [[0, 0], [320, 240]]
    skeleton = await make(client, name="k", type="image_keypoints", labels=[{"name": "head"}, {"name": "foot"}])
    head = label(skeleton, "head")
    await client.put(
        answer_url(skeleton),
        json={"keypoints": [{"instance": 0, "label_id": head, "x": 0.5, "y": 0.5, "occluded": True}]},
    )
    person = (await client.get(export_url(skeleton))).json()["annotations"][0]
    assert (person["keypoints"], person["num_keypoints"]) == ([320, 240, 1, 0, 0, 0], 1)


async def test_captions_and_questions_are_lines_of_json(client, ready) -> None:
    caption = await make(client, name="c", type="image_caption", labels=[])
    await client.put(answer_url(caption), json={"captions": ["A sign"]})
    assert json.loads((await client.get(export_url(caption))).text) == {"image": "train/a.png", "captions": ["A sign"]}
    vqa = await make(client, name="q", type="image_vqa", labels=[])
    await client.put(answer_url(vqa), json={"pairs": [{"question": "What?", "answer": "Stop"}]})
    assert json.loads((await client.get(export_url(vqa))).text) == {
        "image": "train/a.png",
        "question": "What?",
        "answer": "Stop",
    }


async def test_the_first_answer_counts_unless_an_annotator_is_asked(client, ready, db, login) -> None:
    task = await make(client)
    stop, yld = label(task, "stop"), label(task, "yield")
    await client.put(answer_url(task), json={"label_id": stop})
    await share(db, DATASET, "u3", "annotator")
    login("u3", "eve")
    await client.put(answer_url(task), json={"label_id": yld})
    await client.put(answer_url(task, row=1), json={"label_id": yld})
    login("u1", "ada")
    rows = lambda text: [(json.loads(x)["image"], json.loads(x)["label"]) for x in text.splitlines()]  # noqa: E731
    assert rows((await client.get(export_url(task, format="jsonl"))).text) == [
        ("train/a.png", "stop"),
        ("train/b.jpg", "yield"),
    ]
    assert rows((await client.get(export_url(task, format="jsonl", annotator="eve"))).text) == [
        ("train/a.png", "yield"),
        ("train/b.jpg", "yield"),
    ]
    assert (await client.get(export_url(task, format="jsonl", annotator="nobody"))).text == ""


async def test_an_answer_to_an_image_that_changed_is_left_out(client, ready, work) -> None:
    task = await make(client)
    await client.put(answer_url(task, row=0), json={"label_id": label(task, "stop")})
    await client.put(answer_url(task, row=1), json={"label_id": label(task, "stop")})
    await push(client, part("train/a.png", png(641, 480), "image/png"), address=f"/api/datasets/{DATASET}")
    await work()
    exported = (await client.get(export_url(task, format="jsonl"))).text.splitlines()
    assert [json.loads(x)["image"] for x in exported] == ["train/b.jpg"]


async def test_only_the_people_who_edit_the_dataset_export(client, ready, db, login) -> None:
    task = await make(client)
    await share(db, DATASET, "u2", "reader")
    await share(db, DATASET, "u3", "annotator")
    for user, name in (("u2", "bob"), ("u3", "eve")):
        login(user, name)
        assert (await client.get(export_url(task))).status_code == 403, name
    login("u9", "mallory")
    assert (await client.get(export_url(task))).status_code == 404
    login("u1", "ada")
    assert (await client.get(export_url(task))).status_code == 200


async def test_a_format_that_does_not_fit_the_task_is_refused(client, ready) -> None:
    task = await make(client)
    for fmt in ("coco", "nope"):
        assert (await client.get(export_url(task, format=fmt))).status_code == 422
    assert (await client.get("/api/tasks/00000000-0000-0000-0000-000000000000/export")).status_code == 404


async def test_the_size_of_an_image_is_needed_for_pixels(client: httpx2.AsyncClient, ready) -> None:
    await push(client, part("train/z.png", b"not an image at all", "image/png"), address=f"/api/datasets/{DATASET}")
    task = await make(client, name="d", type="image_detection", labels=[{"name": "stop"}])
    row = next(
        r
        for r in (await client.get(f"/api/tasks/{task['id']}/rows")).json()["rows"]
        if r["image"]["path"] == "train/z.png"
    )
    await client.put(answer_url(task, row=row["row_index"]), json={"objects": []})
    assert (await client.get(export_url(task, format="coco"))).status_code == 422
    assert (await client.get(export_url(task, format="yolo"))).status_code == 200
