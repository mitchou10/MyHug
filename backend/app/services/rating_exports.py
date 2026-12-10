"""The ratings of images, sounds, videos and series as a file: one line for each element that was rated."""

import csv
import io
import json
from dataclasses import dataclass

RATING_TYPES = ("image_rating", "audio_rating", "video_rating", "timeseries_rating")
FORMATS: dict[str, tuple[str, ...]] = {task_type: ("jsonl", "csv") for task_type in RATING_TYPES}
COLUMNS = ("split", "row_index", "path", "value", "annotator", "reason")


@dataclass(frozen=True)
class Rating:
    split: str
    row_index: int
    # The file of the element (for a series, the key of the series).
    path: str
    value: float
    annotator: str
    reason: str | None


def build(fmt: str, ratings: list[Rating]) -> bytes:
    """`jsonl`: one JSON object a line. `csv`: a header, then a line each. The value is a number in both."""
    rows = [
        dict(zip(COLUMNS, (r.split, r.row_index, r.path, r.value, r.annotator, r.reason), strict=True)) for r in ratings
    ]
    if fmt == "jsonl":
        return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "reason": row["reason"] or ""})
    return out.getvalue().encode()
