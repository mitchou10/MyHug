"""The files an export of the objects followed in videos is made of. Pure functions: they are given the tracks (one list
for each video, chosen by the service) and give back files. The boxes are fractions of the frame: they are turned into
pixels with the size of the video, and sampled image by image with `tracking.box_at`."""

import csv
import io
import json
from dataclasses import dataclass, field

from app.services.tracking import Keyframe, frames

# What the objects followed can be exported to: the first one is the default.
FORMATS: dict[str, tuple[str, ...]] = {"video_tracking": ("mot", "csv", "json")}
# The formats that put the boxes in pixels, image by image: the frame rate and the size of every video are needed.
SAMPLED = ("mot",)

File = tuple[str, bytes]


@dataclass(frozen=True)
class Trace:
    """An object followed in a video: its label (and the number of it in the task, from 1) and its keyframes."""

    label: str
    class_id: int
    keyframes: list[Keyframe]


@dataclass(frozen=True)
class Footage:
    """One video with the objects followed in it, chosen for it."""

    split: str
    row_index: int
    name: str
    duration: float
    fps: float | None = None
    width: int | None = None
    height: int | None = None
    traces: list[Trace] = field(default_factory=list)


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name.rsplit("/", 1)[-1] else name


def _mot(videos: list[Footage], names: list[str]) -> list[File]:
    """MOT Challenge: for each video, `gt/gt.txt` with a line `frame, id, left, top, width, height, 1, class, 1` for
    each object on each image where it is seen. Images and ids count from 1."""
    files: list[File] = [("labels.txt", "".join(f"{i} {n}\n" for i, n in enumerate(names, start=1)).encode())]
    for video in videos:
        assert video.fps and video.width and video.height
        lines = []
        for number, trace in enumerate(video.traces, start=1):
            for frame, (x1, y1, x2, y2) in frames(trace.keyframes, video.fps, video.duration):
                left, top = x1 * video.width, y1 * video.height
                lines.append(
                    (frame, number, f"{frame},{number},{left:.2f},{top:.2f},{(x2 - x1) * video.width:.2f},"
                     f"{(y2 - y1) * video.height:.2f},1,{trace.class_id},1\n")
                )  # fmt: skip
        files.append((f"{_stem(video.name)}/gt/gt.txt", "".join(line for _, _, line in sorted(lines)).encode()))
    return files


def _csv(videos: list[Footage]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["file", "split", "track", "label", "t", "x1", "y1", "x2", "y2", "outside"])
    for v in videos:
        for number, trace in enumerate(v.traces, start=1):
            for k in sorted(trace.keyframes, key=lambda k: k.t):
                writer.writerow(
                    [v.name, v.split, number, trace.label, f"{k.t:g}", *(f"{c:g}" for c in k.box), int(k.outside)]
                )
    return out.getvalue().encode()


def _json(videos: list[Footage]) -> bytes:
    rows = [
        {
            "file": v.name,
            "split": v.split,
            "tracks": [
                {
                    "id": number,
                    "label": trace.label,
                    "keyframes": [
                        {"t": k.t, "box": list(k.box), "outside": k.outside}
                        for k in sorted(trace.keyframes, key=lambda k: k.t)
                    ],
                }
                for number, trace in enumerate(v.traces, start=1)
            ],
        }
        for v in videos
    ]
    return json.dumps(rows, ensure_ascii=False, indent=2).encode()


def build(fmt: str, videos: list[Footage], names: list[str]) -> list[File]:
    """The files of an export, in the format asked. `names` are the labels of the task, in order."""
    if fmt == "mot":
        return _mot(videos, names)
    if fmt == "json":
        return [("tracks.json", _json(videos))]
    return [("tracks.csv", _csv(videos))]
