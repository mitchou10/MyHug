"""What a trainer is given to learn from: one file for the rows to train on (each with its answer) and one for the
rows held out (the inputs only: their answers never leave the platform). Made when the training is launched, from the
answers as they were counted, so that what is learnt from is what was told to the person."""

import json
import uuid
from dataclasses import dataclass
from typing import Any

from app.models import Annotation, AnnotationLabel, AnnotationTask, Dataset
from app.repositories.annotations import AnnotationRepository
from app.services.actor import Actor
from app.services.annotations import TABULAR, AnnotationService

# The kinds of task a trainer can be given the answers of. The answer has the form of the task.
SUPPORTED = ("classification", "ner", "qa", "row_label", "regression")
PAGE = 100
CONTENT_TYPE = "application/x-ndjson"
TRAIN, HELD_OUT, TRUTH = "train", "held_out", "truth"
# The kinds of task whose answer the platform can score: one label, or a number, for each row. The others (passages,
# pairs of a question and an answer) are learnt from but not scored yet.
SCORED = ("classification", "row_label", "regression")


@dataclass(frozen=True)
class DataFile:
    key: str
    rows: int


def key_of(job_id: uuid.UUID, part: str) -> str:
    return f"training/{job_id}/{part}.jsonl"


def row_key(split: str, row_index: int) -> str:
    """How a row is told apart in the predictions and in the truth: its split and its place in it."""
    return f"{split}:{row_index}"


def truth_of(task_type: str, answer: dict[str, Any]) -> Any:
    """What a prediction is compared to: the label of the row, or its number."""
    return answer.get("value") if task_type == "regression" else answer.get("label")


async def read_inputs(
    annotations: AnnotationService,
    actor: Actor,
    task: AnnotationTask,
    dataset: Dataset,
    wanted: set[tuple[str, int]],
) -> dict[tuple[str, int], dict[str, Any]]:
    """The inputs of the rows wanted, read as the person who launched the training may read them: the text of the
    row, or the columns and the cells of a table row. A row that is gone is not in the answer."""
    by_split: dict[str, set[int]] = {}
    for split, row in wanted:
        by_split.setdefault(split, set()).add(row)
    found: dict[tuple[str, int], dict[str, Any]] = {}
    for split, rows in by_split.items():
        last, offset = max(rows), 0
        while offset <= last:
            names, page, column = await annotations.window(actor, task, dataset, split, offset, PAGE)
            if not page:
                break
            for i, row in enumerate(page):
                if offset + i not in rows:
                    continue
                if task.type in TABULAR or column is None:
                    found[(split, offset + i)] = {"columns": names, "values": list(row)}
                else:
                    found[(split, offset + i)] = {"text": str(row[column] or "")}
            offset += len(page)
    return found


async def answers_of(
    answers: AnnotationRepository,
    task: AnnotationTask,
    labels: list[AnnotationLabel],
    given: list[Annotation],
) -> dict[uuid.UUID, dict[str, Any]]:
    """The answers as the form of their task: a label name, a number, passages, pairs of a question and an answer."""
    names = {label.id: label.name for label in labels}
    ids = [a.id for a in given]
    spans = await answers.spans_of(ids) if task.type == "ner" else {}
    pairs = await answers.pairs_of(ids) if task.type == "qa" else {}
    out: dict[uuid.UUID, dict[str, Any]] = {}
    for a in given:
        if task.type == "regression":
            out[a.id] = {"value": float(a.value) if a.value is not None else None}
        elif task.type == "ner":
            out[a.id] = {
                "entities": [
                    {"start": s.start_char, "end": s.end_char, "label": names.get(s.label_id, ""), "text": s.text}
                    for s in spans.get(a.id, [])
                ]
            }
        elif task.type == "qa":
            out[a.id] = {
                "pairs": [
                    {"question": p.question, "answer": p.answer, "start": p.answer_start_char, "end": p.answer_end_char}
                    for p, _ in pairs.get(a.id, [])
                ]
            }
        else:
            out[a.id] = {"label": names.get(a.label_id) if a.label_id else None}
    return out


def lines(records: list[dict[str, Any]]) -> bytes:
    return b"".join(json.dumps(r, ensure_ascii=False, default=str).encode() + b"\n" for r in records)
