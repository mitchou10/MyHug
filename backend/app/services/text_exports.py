"""The texts written for the rows of a table or of a text dataset (text to text) as a file: one line for each row that
was answered."""

import csv
import io
import json
from dataclasses import dataclass, field

FORMATS: dict[str, tuple[str, ...]] = {"text_to_text": ("jsonl", "csv")}
COLUMNS = ("split", "row_index", "source", "reference", "target", "answers", "annotator", "reason")


@dataclass(frozen=True)
class Written:
    split: str
    row_index: int
    source: str
    # The reference of the row, when the task has a column of references.
    reference: str | None
    # What the annotator wrote: the first text is the `target`, all of them are the `answers`.
    answers: list[str] = field(default_factory=list)
    annotator: str = ""
    reason: str | None = None


def build(fmt: str, rows: list[Written]) -> bytes:
    """`jsonl`: one JSON object a line, `reference` only when the task has one. `csv`: a header, then a line each, the
    answers as a JSON list in one cell."""
    if fmt == "jsonl":
        out = []
        for r in rows:
            line: dict[str, object] = {"split": r.split, "row_index": r.row_index, "source": r.source}
            if r.reference is not None:
                line["reference"] = r.reference
            line |= {"target": r.answers[0], "answers": r.answers, "annotator": r.annotator, "reason": r.reason}
            out.append(json.dumps(line, ensure_ascii=False) + "\n")
        return "".join(out).encode()
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for r in rows:
        writer.writerow(
            [
                r.split,
                r.row_index,
                r.source,
                r.reference or "",
                r.answers[0],
                json.dumps(r.answers, ensure_ascii=False),
                r.annotator,
                r.reason or "",
            ]
        )
    return buffer.getvalue().encode()
