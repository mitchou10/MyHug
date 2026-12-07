import io
import json
import zlib

import pyarrow.parquet as pq

from app.services.image_exports import Landmark, Shape, Shot, build

SQUARE = [(0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)]


def shot(**changes) -> Shot:
    base = {"split": "train", "row_index": 0, "path": "train/a.png", "width": 8, "height": 4}
    return Shot(**{**base, **changes})


def pixels(png: bytes) -> list[list[int]]:
    """The pixels of a PNG made by the export (8 bits, grayscale, no filter)."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    at, data = 8, b""
    while at < len(png):
        size = int.from_bytes(png[at : at + 4], "big")
        kind = png[at + 4 : at + 8]
        if kind == b"IDAT":
            data += png[at + 8 : at + 8 + size]
        at += 12 + size
    raw = zlib.decompress(data)
    return [list(raw[1 + y * (width + 1) : (y + 1) * (width + 1)]) for y in range(height)]


def test_the_labels_of_a_classification_go_to_a_parquet_column() -> None:
    [(name, data)] = build(
        "image_classification", "parquet", "kind", ["stop"], [shot(labels=["stop"]), shot(row_index=1, path="b.png")]
    )
    table = pq.read_table(io.BytesIO(data)).to_pydict()
    assert (name, table["label"], table["path"]) == ("labels.parquet", ["stop", None], ["train/a.png", "b.png"])
    [(_, many)] = build("image_classification", "parquet", "kind", ["a", "b"], [shot(labels=["a", "b"])], multiple=True)
    assert pq.read_table(io.BytesIO(many)).to_pydict()["labels"] == [["a", "b"]]


def test_captions_and_questions_are_lines_of_json() -> None:
    [(name, data)] = build("image_caption", "jsonl", "c", [], [shot(captions=["A sign.", "Red"])])
    assert (name, json.loads(data)) == ("caption.jsonl", {"image": "train/a.png", "captions": ["A sign.", "Red"]})
    [(_, data)] = build("image_vqa", "jsonl", "q", [], [shot(pairs=[("What?", "Stop"), ("Colour?", "Red")])])
    assert [json.loads(line) for line in data.splitlines()] == [
        {"image": "train/a.png", "question": "What?", "answer": "Stop"},
        {"image": "train/a.png", "question": "Colour?", "answer": "Red"},
    ]


def test_coco_has_the_box_the_polygon_and_the_area_in_pixels() -> None:
    [(name, data)] = build("image_detection", "coco", "d", ["a", "b"], [shot(shapes=[Shape("b", SQUARE)])])
    coco = json.loads(data)
    assert name == "annotations.json"
    assert coco["images"] == [{"id": 1, "file_name": "train/a.png", "width": 8, "height": 4}]
    assert [c["name"] for c in coco["categories"]] == ["a", "b"]
    [annotation] = coco["annotations"]
    assert (annotation["category_id"], annotation["bbox"], annotation["area"]) == (2, [2, 1, 4, 2], 8)
    assert annotation["segmentation"] == [[2, 1, 6, 1, 6, 3, 2, 3]]


def test_coco_keypoints_say_which_points_are_missing_or_hidden() -> None:
    points = [
        Landmark(0, "top", 0.5, 0.25, False),
        Landmark(0, "foot", 0.5, 0.75, True),
        Landmark(1, "top", 0.25, 0.25, False),
    ]
    [(_, data)] = build("image_keypoints", "coco", "person", ["top", "mid", "foot"], [shot(landmarks=points)])
    coco = json.loads(data)
    assert coco["categories"][0]["keypoints"] == ["top", "mid", "foot"]
    first, second = coco["annotations"]
    assert first["keypoints"] == [4, 1, 2, 0, 0, 0, 4, 3, 1] and first["num_keypoints"] == 2
    assert second["keypoints"][:3] == [2, 1, 2] and second["num_keypoints"] == 1


def test_yolo_boxes_are_fractions_of_the_image_and_classes_start_at_zero() -> None:
    files = dict(
        build("image_detection", "yolo", "d", ["a", "b"], [shot(shapes=[Shape("b", SQUARE)]), shot(path="x/e.png")])
    )
    assert files["classes.txt"] == b"a\nb\n"
    assert files["labels/train/a.txt"] == b"1 0.500000 0.500000 0.500000 0.500000\n"
    assert files["labels/x/e.txt"] == b""


def test_pascal_voc_has_the_size_and_the_boxes_in_pixels() -> None:
    files = dict(build("image_detection", "voc", "d", ["a & b"], [shot(shapes=[Shape("a & b", SQUARE)])]))
    xml = files["Annotations/train/a.xml"].decode()
    assert "<width>8</width>" in xml and "<name>a &amp; b</name>" in xml
    assert "<xmin>2</xmin>" in xml and "<ymax>3</ymax>" in xml


def test_a_mask_holds_the_number_of_the_class_of_each_pixel() -> None:
    other = [(0.0, 0.0), (0.5, 0.0), (0.5, 0.5)]
    files = dict(
        build("image_segmentation", "masks", "s", ["a", "b"], [shot(shapes=[Shape("a", SQUARE), Shape("b", other)])])
    )
    assert files["classes.txt"] == b"0 background\n1 a\n2 b\n"
    grid = pixels(files["masks/train/a.png"])
    assert (len(grid), len(grid[0])) == (4, 8)
    assert grid[2][2:6] == [1, 1, 1, 1]  # the square, in its rows 1 and 2
    assert grid[1][2:6] == [1, 2, 1, 1]  # and the triangle over it, which reaches the pixel 3 of the row 1
    assert grid[3] == [0] * 8 and grid[0][7] == 0
    assert grid[0][1:4] == [2, 2, 2] and grid[0][0] == 0  # the triangle is above the diagonal of its corner


def test_lines_are_geojson_in_pixels() -> None:
    [(name, data)] = build(
        "image_polyline", "geojson", "l", ["road"], [shot(shapes=[Shape("road", [(0, 0), (0.5, 0.5)])])]
    )
    [feature] = json.loads(data)["features"]
    assert name == "lines.geojson"
    assert feature["geometry"] == {"type": "LineString", "coordinates": [[0, 0], [4, 2]]}
    assert feature["properties"]["label"] == "road"
