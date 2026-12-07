"""The files an export of an image task is made of. Pure functions: they are given the answers (one per image, chosen by
the service) and the size of each image, and give back files. Points are fractions of the image (0 to 1) and are
converted to pixels with the size of the image, which is why an image of an unknown size cannot be exported to a format
in pixels."""

import io
import json
import struct
import zlib
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

import pyarrow as pa
import pyarrow.parquet as pq

Point = tuple[float, float]

# What each kind of task can be exported to: the first one is the default.
FORMATS: dict[str, tuple[str, ...]] = {
    "image_classification": ("parquet", "jsonl"),
    "image_caption": ("jsonl",),
    "image_vqa": ("jsonl",),
    "image_detection": ("coco", "yolo", "voc"),
    "image_segmentation": ("coco", "masks"),
    "image_polyline": ("geojson",),
    "image_keypoints": ("coco",),
}
# The formats that put coordinates in pixels (or draw them): the size of every image has to be known.
PIXELS = ("coco", "voc", "masks", "geojson")


@dataclass(frozen=True)
class Shape:
    label: str
    points: list[Point]


@dataclass(frozen=True)
class Landmark:
    instance: int
    label: str
    x: float
    y: float
    occluded: bool


@dataclass(frozen=True)
class Shot:
    """One image with the answer chosen for it. Labels are given by name; their order is the one of the task."""

    split: str
    row_index: int
    path: str
    width: int | None
    height: int | None
    labels: list[str] = field(default_factory=list)
    captions: list[str] = field(default_factory=list)
    pairs: list[tuple[str, str]] = field(default_factory=list)
    shapes: list[Shape] = field(default_factory=list)
    landmarks: list[Landmark] = field(default_factory=list)


File = tuple[str, bytes]


def _json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, indent=2).encode()


def _stem(path: str) -> str:
    return path.rsplit(".", 1)[0] if "." in path.rsplit("/", 1)[-1] else path


def _px(shot: Shot, p: Point) -> tuple[float, float]:
    assert shot.width is not None and shot.height is not None
    return round(p[0] * shot.width, 2), round(p[1] * shot.height, 2)


def _box(points: list[Point]) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _area(points: list[tuple[float, float]]) -> float:
    """The area of a polygon (the shoelace formula)."""
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1], strict=True):
        total += x1 * y2 - x2 * y1
    return round(abs(total) / 2, 2)


# ---- classification, captions, questions


def _table(shots: list[Shot], multiple: bool) -> bytes:
    columns: dict[str, list] = {"split": [], "row_index": [], "path": []}
    columns["labels" if multiple else "label"] = []
    for s in shots:
        columns["split"].append(s.split)
        columns["row_index"].append(s.row_index)
        columns["path"].append(s.path)
        columns["labels" if multiple else "label"].append(s.labels if multiple else (s.labels[0] if s.labels else None))
    out = io.BytesIO()
    pq.write_table(pa.table(columns), out)
    return out.getvalue()


def _lines(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()


def _jsonl(task_type: str, shots: list[Shot], multiple: bool) -> bytes:
    if task_type == "image_caption":
        return _lines([{"image": s.path, "captions": s.captions} for s in shots])
    if task_type == "image_vqa":
        return _lines([{"image": s.path, "question": q, "answer": a} for s in shots for q, a in s.pairs])
    return _lines(
        [{"image": s.path, **({"labels": s.labels} if multiple else {"label": (s.labels or [None])[0]})} for s in shots]
    )


# ---- COCO


def _coco(task_type: str, task_name: str, names: list[str], shots: list[Shot]) -> bytes:
    keypoints = task_type == "image_keypoints"
    categories: list[dict] = (
        [{"id": 1, "name": task_name, "supercategory": "", "keypoints": names, "skeleton": []}]
        if keypoints
        else [{"id": i + 1, "name": n, "supercategory": ""} for i, n in enumerate(names)]
    )
    images: list[dict] = []
    annotations: list[dict] = []
    for image_id, s in enumerate(shots, start=1):
        images.append({"id": image_id, "file_name": s.path, "width": s.width, "height": s.height})
        if keypoints:
            for number in sorted({k.instance for k in s.landmarks}):
                placed = {k.label: k for k in s.landmarks if k.instance == number}
                flat: list[float] = []
                for name in names:
                    k = placed.get(name)
                    x, y = _px(s, (k.x, k.y)) if k else (0, 0)
                    flat += [x, y, 0 if k is None else (1 if k.occluded else 2)]
                xs = [flat[i] for i in range(0, len(flat), 3) if flat[i + 2]]
                ys = [flat[i + 1] for i in range(0, len(flat), 3) if flat[i + 2]]
                box = (
                    [min(xs), min(ys), round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)] if xs else [0, 0, 0, 0]
                )
                annotations.append(
                    {"id": len(annotations) + 1, "image_id": image_id, "category_id": 1, "keypoints": flat,
                     "num_keypoints": len(xs), "bbox": box, "area": round(box[2] * box[3], 2), "iscrowd": 0}
                )  # fmt: skip
            continue
        for shape in s.shapes:
            pixels = [_px(s, p) for p in shape.points]
            x1, y1, x2, y2 = _box([(x, y) for x, y in pixels])
            annotations.append(
                {"id": len(annotations) + 1, "image_id": image_id, "category_id": names.index(shape.label) + 1,
                 "bbox": [x1, y1, round(x2 - x1, 2), round(y2 - y1, 2)], "area": _area(pixels),
                 "segmentation": [[c for p in pixels for c in p]], "iscrowd": 0}
            )  # fmt: skip
    return _json({"images": images, "annotations": annotations, "categories": categories})


# ---- YOLO and Pascal VOC


def _yolo(names: list[str], shots: list[Shot]) -> list[File]:
    files: list[File] = [("classes.txt", ("\n".join(names) + "\n").encode())]
    for s in shots:
        lines = []
        for shape in s.shapes:
            x1, y1, x2, y2 = _box(shape.points)
            lines.append(
                f"{names.index(shape.label)} {(x1 + x2) / 2:.6f} {(y1 + y2) / 2:.6f} {x2 - x1:.6f} {y2 - y1:.6f}"
            )
        files.append((f"labels/{_stem(s.path)}.txt", ("\n".join(lines) + ("\n" if lines else "")).encode()))
    return files


def _voc(names: list[str], shots: list[Shot]) -> list[File]:
    files: list[File] = [("labels.txt", ("\n".join(names) + "\n").encode())]
    for s in shots:
        objects = ""
        for shape in s.shapes:
            x1, y1, x2, y2 = _box([_px(s, p) for p in shape.points])
            objects += (
                f"  <object>\n    <name>{escape(shape.label)}</name>\n    <difficult>0</difficult>\n    <bndbox>\n"
                f"      <xmin>{round(x1)}</xmin>\n      <ymin>{round(y1)}</ymin>\n"
                f"      <xmax>{round(x2)}</xmax>\n      <ymax>{round(y2)}</ymax>\n    </bndbox>\n  </object>\n"
            )
        xml = (
            f"<annotation>\n  <filename>{escape(s.path)}</filename>\n"
            f"  <size>\n    <width>{s.width}</width>\n    <height>{s.height}</height>\n"
            "    <depth>3</depth>\n  </size>\n"
            f"{objects}</annotation>\n"
        )
        files.append((f"Annotations/{_stem(s.path)}.xml", xml.encode()))
    return files


# ---- masks


def _png(width: int, height: int, rows: list[bytearray]) -> bytes:
    """An 8-bit grayscale PNG: the value of a pixel is the number of its class (0 for the background)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def _fill(rows: list[bytearray], width: int, height: int, points: list[tuple[float, float]], value: int) -> None:
    """Paints a polygon (even-odd rule), one scanline at a time, through the middle of each row of pixels."""
    edges = list(zip(points, points[1:] + points[:1], strict=True))
    top, bottom = max(0, int(min(p[1] for p in points))), min(height - 1, int(max(p[1] for p in points)))
    for y in range(top, bottom + 1):
        mid = y + 0.5
        crossings = sorted(
            x1 + (mid - y1) * (x2 - x1) / (y2 - y1)
            for (x1, y1), (x2, y2) in edges
            if (y1 <= mid < y2) or (y2 <= mid < y1)
        )
        for left, right in zip(crossings[::2], crossings[1::2], strict=False):
            start, stop = max(0, round(left)), min(width, round(right))
            if stop > start:
                rows[y][start:stop] = bytes([value]) * (stop - start)


def _masks(names: list[str], shots: list[Shot]) -> list[File]:
    files: list[File] = [
        ("classes.txt", ("0 background\n" + "".join(f"{i + 1} {n}\n" for i, n in enumerate(names))).encode())
    ]
    for s in shots:
        assert s.width is not None and s.height is not None
        rows = [bytearray(s.width) for _ in range(s.height)]
        for shape in s.shapes:  # a shape drawn later is over the ones before
            _fill(
                rows,
                s.width,
                s.height,
                [(p[0] * s.width, p[1] * s.height) for p in shape.points],
                names.index(shape.label) + 1,
            )
        files.append((f"masks/{_stem(s.path)}.png", _png(s.width, s.height, rows)))
    return files


# ---- GeoJSON


def _geojson(shots: list[Shot]) -> bytes:
    features = [
        {
            "type": "Feature",
            "properties": {"image": s.path, "label": shape.label, "width": s.width, "height": s.height},
            "geometry": {"type": "LineString", "coordinates": [list(_px(s, p)) for p in shape.points]},
        }
        for s in shots
        for shape in s.shapes
    ]
    return _json({"type": "FeatureCollection", "features": features})


# ---- the whole export


def build(
    task_type: str, fmt: str, task_name: str, names: list[str], shots: list[Shot], *, multiple: bool = False
) -> list[File]:
    """The files of an export, in the format asked. `names` are the labels of the task, in order."""
    if fmt == "parquet":
        return [("labels.parquet", _table(shots, multiple))]
    if fmt == "jsonl":
        return [(f"{task_type.removeprefix('image_')}.jsonl", _jsonl(task_type, shots, multiple))]
    if fmt == "coco":
        return [("annotations.json", _coco(task_type, task_name, names, shots))]
    if fmt == "yolo":
        return _yolo(names, shots)
    if fmt == "voc":
        return _voc(names, shots)
    if fmt == "masks":
        return _masks(names, shots)
    return [("lines.geojson", _geojson(shots))]
