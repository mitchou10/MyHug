"""What a person changed of a proposal. The server alone decides it, from the proposal and the answer, so that a screen
cannot say "accepted" for something it corrected.

Both sides are **payloads**: the JSON shape of an answer (a label, passages, pairs, a number, cells). `same` tells
whether the answer is the proposal; `effort` says how much was redone, from 0 (nothing) to 1 (everything)."""

from difflib import SequenceMatcher
from typing import Any


def payload_of(body: Any) -> dict[str, Any]:
    """The JSON shape of an answer (an `AnswerBody`), which is also how a proposal is kept."""
    out: dict[str, Any] = {}
    if body.label_id is not None:
        out["label_id"] = str(body.label_id)
    if body.labels is not None:
        out["labels"] = [str(i) for i in body.labels]
    if body.captions is not None:
        out["captions"] = list(body.captions)
    if body.reason:
        out["reason"] = body.reason
    if body.value is not None:
        out["value"] = str(body.value)
    if body.spans is not None:
        out["spans"] = [
            {"start": s.start, "end": s.end, "label_id": str(s.label_id), "value": s.value, "reason": s.reason}
            for s in body.spans
        ]
    if body.pairs is not None:
        out["pairs"] = [
            {
                "question": p.question,
                "answer": p.answer,
                "answer_span": list(p.answer_span) if p.answer_span else None,
                "sources": [list(s) for s in p.sources],
                "reason": p.reason,
            }
            for p in body.pairs
        ]
    if body.cells is not None:
        out["cells"] = [
            {
                "column": c.column,
                "issue_label_id": str(c.issue_label_id),
                "corrected_value": c.corrected_value,
                "reason": c.reason,
            }
            for c in body.cells
        ]
    return out


def _span(item: dict[str, Any]) -> tuple[int, int, str, str]:
    return item["start"], item["end"], item["label_id"], item.get("value") or ""


def _pair(item: dict[str, Any]) -> tuple[str, str, tuple[int, ...], tuple[tuple[int, int], ...]]:
    span = item.get("answer_span")
    sources = tuple(sorted((s, e) for s, e in item.get("sources", [])))
    return item["question"].strip(), (item.get("answer") or "").strip(), tuple(span) if span else (), sources


def _cell(item: dict[str, Any]) -> tuple[str, str, str]:
    return item["column"], item["issue_label_id"], item.get("corrected_value") or ""


def canonical(payload: dict[str, Any]) -> dict[str, Any]:
    """What counts when two payloads are compared: a reason is a comment, not a correction."""
    return {
        "label_id": payload.get("label_id"),
        "labels": sorted(payload.get("labels") or []),
        "captions": [c.strip() for c in payload.get("captions") or []],
        "value": None if payload.get("value") is None else float(payload["value"]),
        "spans": sorted(_span(s) for s in payload.get("spans") or []),
        "pairs": [_pair(p) for p in payload.get("pairs") or []],
        "cells": sorted(_cell(c) for c in payload.get("cells") or []),
    }


def same(proposal: dict[str, Any], answer: dict[str, Any]) -> bool:
    return canonical(proposal) == canonical(answer)


def _iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    union = (a[1] - a[0]) + (b[1] - b[0]) - inter
    return inter / union if union else 0.0


def _spans_effort(proposed: list[dict[str, Any]], given: list[dict[str, Any]]) -> float:
    """1 - F-measure of the passages, a passage matching one of the same label that overlaps it by half or more."""
    if not proposed and not given:
        return 0.0
    free = list(given)
    hits = 0
    for p in proposed:
        best = max(
            (
                g
                for g in free
                if g["label_id"] == p["label_id"] and _iou((p["start"], p["end"]), (g["start"], g["end"])) >= 0.5
            ),
            key=lambda g: _iou((p["start"], p["end"]), (g["start"], g["end"])),
            default=None,
        )
        if best is not None:
            free.remove(best)
            hits += 1
    if hits == 0:
        return 1.0
    precision, recall = hits / len(proposed), hits / len(given)
    return 1 - 2 * precision * recall / (precision + recall)


def _pairs_effort(proposed: list[dict[str, Any]], given: list[dict[str, Any]]) -> float:
    """The questions in the same order: each is as far as its text differs; one added or removed counts 1."""
    size = max(len(proposed), len(given))
    if size == 0:
        return 0.0
    total = float(abs(len(proposed) - len(given)))
    for p, g in zip(proposed, given, strict=False):
        before, after = _pair(p), _pair(g)
        if before == after:
            continue
        text = lambda x: f"{x[0]}\n{x[1]}"  # noqa: E731
        total += 1 - SequenceMatcher(None, text(before), text(after)).ratio()
    return total / size


def _labels_effort(proposed: list[str], given: list[str]) -> float:
    """1 - Jaccard of the labels of an image: the labels both sides have, over the labels either has."""
    before, after = set(proposed), set(given)
    union = before | after
    return 1 - len(before & after) / len(union) if union else 0.0


def _captions_effort(proposed: list[str], given: list[str]) -> float:
    """The descriptions in the same order: each is as far as its text differs; one added or removed counts 1."""
    size = max(len(proposed), len(given))
    if size == 0:
        return 0.0
    total = float(abs(len(proposed) - len(given)))
    for p, g in zip(proposed, given, strict=False):
        total += 1 - SequenceMatcher(None, p.strip(), g.strip()).ratio()
    return total / size


def _cells_effort(proposed: list[dict[str, Any]], given: list[dict[str, Any]]) -> float:
    """The part of the flagged cells that differ (a column flagged by one side only, or flagged otherwise)."""
    before, after = {c["column"]: _cell(c) for c in proposed}, {c["column"]: _cell(c) for c in given}
    columns = before.keys() | after.keys()
    if not columns:
        return 0.0
    return sum(1 for c in columns if before.get(c) != after.get(c)) / len(columns)


def effort(
    task_type: str, proposal: dict[str, Any], answer: dict[str, Any], scale: tuple[float, float] | None
) -> float:
    """How much of the proposal was redone. Never more than 1, and 0 only when `same` is true."""
    if same(proposal, answer):
        return 0.0
    if task_type == "regression":
        low, high = scale or (0.0, 1.0)
        if proposal.get("value") is None or answer.get("value") is None or high <= low:
            return 1.0
        score = abs(float(answer["value"]) - float(proposal["value"])) / (high - low)
    elif task_type == "ner":
        score = _spans_effort(proposal.get("spans") or [], answer.get("spans") or [])
    elif task_type in ("qa", "image_vqa"):
        score = _pairs_effort(proposal.get("pairs") or [], answer.get("pairs") or [])
    elif task_type == "cell_review":
        score = _cells_effort(proposal.get("cells") or [], answer.get("cells") or [])
    elif task_type == "image_caption":
        score = _captions_effort(proposal.get("captions") or [], answer.get("captions") or [])
    elif task_type == "image_classification" and (proposal.get("labels") or answer.get("labels")):
        score = _labels_effort(proposal.get("labels") or [], answer.get("labels") or [])
    else:
        score = 1.0  # a label: it is the same or it is not
    return min(1.0, max(score, 1e-6))
