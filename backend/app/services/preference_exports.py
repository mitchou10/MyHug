"""The answers to a preference (which of two outputs is better) as a file: the shape preference models are trained on."""

import csv
import io
import json
from dataclasses import dataclass, field

FORMATS: dict[str, tuple[str, ...]] = {"preference": ("jsonl", "csv")}
COLUMNS = (
    "split", "row_index", "prompt", "output_a", "output_b", "better", "chosen", "rejected", "criteria", "annotator",
    "reason",
)  # fmt: skip


@dataclass(frozen=True)
class Judged:
    split: str
    row_index: int
    prompt: str
    output_a: str
    output_b: str
    # `A`, `B` or `tie`.
    better: str
    annotator: str = ""
    criteria: list[str] = field(default_factory=list)
    reason: str | None = None

    @property
    def chosen(self) -> str | None:
        return {"A": self.output_a, "B": self.output_b}.get(self.better)

    @property
    def rejected(self) -> str | None:
        return {"A": self.output_b, "B": self.output_a}.get(self.better)


def build(fmt: str, rows: list[Judged]) -> bytes:
    """`jsonl`: one object a line, `prompt`, `chosen` and `rejected` (a tie has no better one, so it is left out: it
    teaches a preference model nothing). `csv`: every answer, ties included, with `better` as `A`, `B` or `tie`."""
    if fmt == "jsonl":
        out = []
        for r in rows:
            if r.chosen is None:
                continue
            line = {
                "split": r.split,
                "row_index": r.row_index,
                "prompt": r.prompt,
                "chosen": r.chosen,
                "rejected": r.rejected,
                "criteria": r.criteria,
                "annotator": r.annotator,
                "reason": r.reason,
            }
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
                r.prompt,
                r.output_a,
                r.output_b,
                r.better,
                r.chosen or "",
                r.rejected or "",
                json.dumps(r.criteria, ensure_ascii=False),
                r.annotator,
                r.reason or "",
            ]
        )
    return buffer.getvalue().encode()
