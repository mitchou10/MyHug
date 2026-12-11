"""What a person changed of a proposal. The server alone decides it, from the proposal and the answer, so that a screen
cannot say "accepted" for something it corrected.

Both sides are **payloads**: the JSON shape of an answer (a label, passages, pairs, a number, cells). `same` tells
whether the answer is the proposal; `effort` says how much was redone, from 0 (nothing) to 1 (everything)."""

import math
from difflib import SequenceMatcher
from typing import Any

from app.services.agreement import word_distance

GRID = 64  # a shape is compared on a grid of GRID x GRID cells of the image
LINE_TOLERANCE = 0.025  # lines match when their points are this close on average (a fraction of the image)
POINT_TOLERANCE = 0.02  # a keypoint is kept when it moved by less than this (a fraction of the image)


def payload_of(body: Any) -> dict[str, Any]:
    """The JSON shape of an answer (an `AnswerBody`), which is also how a proposal is kept."""
    out: dict[str, Any] = {}
    if body.label_id is not None:
        out["label_id"] = str(body.label_id)
    if body.labels is not None:
        out["labels"] = [str(i) for i in body.labels]
    if getattr(body, "criteria", None):
        out["criteria"] = list(body.criteria)
    if body.captions is not None:
        out["captions"] = list(body.captions)
    if body.objects is not None:
        out["objects"] = [
            {"label_id": str(o.label_id), "points": [list(pt) for pt in o.points], "reason": o.reason}
            for o in body.objects
        ]
    if body.keypoints is not None:
        out["keypoints"] = [
            {"instance": k.instance, "label_id": str(k.label_id), "x": k.x, "y": k.y, "occluded": k.occluded}
            for k in body.keypoints
        ]
    if body.regions is not None:
        out["regions"] = [
            {
                "start": str(r.start),
                "end": str(r.end),
                "track": r.track,
                "label_ids": [str(i) for i in r.label_ids],
                "text": r.text,
                "reason": r.reason,
            }
            for r in body.regions
        ]
    if body.tracks is not None:
        out["tracks"] = [
            {
                "label_id": str(t.label_id),
                "keyframes": [
                    {"t": str(k.t), "box": list(k.box), "outside": k.outside}
                    for k in sorted(t.keyframes, key=lambda k: k.t)
                ],
                "reason": t.reason,
            }
            for t in body.tracks
        ]
    if body.column is not None:
        c = body.column
        out["column"] = {
            "name": c.name,
            "role_label_id": str(c.role_label_id) if c.role_label_id else None,
            "value_type": c.value_type,
            "formats": list(c.formats),
            "unit": c.unit,
            "description": c.description,
        }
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


def _object(item: dict[str, Any]) -> tuple[str, tuple[tuple[float, float], ...]]:
    return item["label_id"], tuple((round(x, 6), round(y, 6)) for x, y in item["points"])


def _keypoint(item: dict[str, Any]) -> tuple[int, str, float, float, bool]:
    return item["instance"], item["label_id"], round(item["x"], 6), round(item["y"], 6), bool(item.get("occluded"))


def _track(item: dict[str, Any]) -> tuple[str, tuple[tuple[float, tuple[float, ...], bool], ...]]:
    frames = sorted(
        (round(float(k["t"]), 4), tuple(round(float(v), 6) for v in k["box"]), bool(k.get("outside")))
        for k in item["keyframes"]
    )
    return item["label_id"], tuple(frames)


def _region(item: dict[str, Any]) -> tuple[int, float, float, tuple[str, ...], str]:
    return (
        item.get("track") or 0,
        round(float(item["start"]), 4),
        round(float(item["end"]), 4),
        tuple(sorted(item.get("label_ids") or [])),
        " ".join((item.get("text") or "").split()),
    )


COLUMN_FIELDS = ("role_label_id", "value_type", "formats", "unit", "description")


def _column(item: dict[str, Any] | None) -> tuple[Any, ...] | None:
    """What a description of a column says, to compare: the formats in any order, the texts without their margins."""
    if not item:
        return None
    return (
        item["name"],
        item.get("role_label_id"),
        item.get("value_type") or "text",
        tuple(sorted(" ".join(f.split()) for f in item.get("formats") or [])),
        " ".join((item.get("unit") or "").split()),
        " ".join((item.get("description") or "").split()),
    )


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
        "objects": sorted(_object(o) for o in payload.get("objects") or []),
        "keypoints": sorted(_keypoint(k) for k in payload.get("keypoints") or []),
        "column": _column(payload.get("column")),
        "regions": sorted(_region(r) for r in payload.get("regions") or []),
        "tracks": sorted(_track(t) for t in payload.get("tracks") or []),
    }


def same(proposal: dict[str, Any], answer: dict[str, Any]) -> bool:
    return canonical(proposal) == canonical(answer)


def _iou(a: tuple[float, float], b: tuple[float, float]) -> float:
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


def _texts_effort(proposed: list[str], given: list[str]) -> float:
    """The texts of a text to text task in the same order: each is as far as its words differ (the edit distance on
    words over the longer text); one added or removed counts 1."""
    size = max(len(proposed), len(given))
    if size == 0:
        return 0.0
    total = float(abs(len(proposed) - len(given)))
    total += sum(word_distance(p, g) for p, g in zip(proposed, given, strict=False))
    return total / size


def _inside(x: float, y: float, points: list[list[float]]) -> bool:
    """Whether (x, y) is in the polygon (even-odd rule: it does not mind the way the polygon turns)."""
    inside = False
    j = len(points) - 1
    for i, (xi, yi) in enumerate(points):
        xj, yj = points[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _mask(points: list[list[float]]) -> int:
    """The cells of the grid a polygon covers, as the bits of a number: two shapes are compared with `&` and `|`."""
    low_x, high_x = min(p[0] for p in points), max(p[0] for p in points)
    low_y, high_y = min(p[1] for p in points), max(p[1] for p in points)
    mask = 0
    for row in range(max(0, int(low_y * GRID) - 1), min(GRID, int(high_y * GRID) + 2)):
        y = (row + 0.5) / GRID
        for col in range(max(0, int(low_x * GRID) - 1), min(GRID, int(high_x * GRID) + 2)):
            x = (col + 0.5) / GRID
            if low_x <= x <= high_x and low_y <= y <= high_y and _inside(x, y, points):
                mask |= 1 << (row * GRID + col)
    return mask


def _overlap(a: int, b: int) -> float:
    """Intersection over union of two masks."""
    union = (a | b).bit_count()
    return (a & b).bit_count() / union if union else 0.0


def _resampled(points: list[list[float]], n: int = 20) -> list[tuple[float, float]]:
    """`n` points spread evenly along a line, so that two lines drawn with other points can be compared."""
    steps = [math.dist(points[i], points[i + 1]) for i in range(len(points) - 1)]
    total = sum(steps)
    if total == 0:
        return [(points[0][0], points[0][1])] * n
    out: list[tuple[float, float]] = []
    segment, walked = 0, 0.0
    for k in range(n):
        goal = total * k / (n - 1)
        while segment < len(steps) - 1 and walked + steps[segment] < goal:
            walked += steps[segment]
            segment += 1
        t = 0.0 if steps[segment] == 0 else min(1.0, (goal - walked) / steps[segment])
        a, b = points[segment], points[segment + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _line_closeness(a: list[list[float]], b: list[list[float]]) -> float:
    """1 when two lines are the same, 0 from `2 * LINE_TOLERANCE` of mean distance (the best of the two ways)."""
    first, second = _resampled(a), _resampled(b)
    gap = min(
        sum(math.dist(p, q) for p, q in zip(first, second, strict=True)) / len(first),
        sum(math.dist(p, q) for p, q in zip(first, reversed(second), strict=True)) / len(first),
    )
    return max(0.0, 1 - gap / (2 * LINE_TOLERANCE))


def _shapes_effort(proposed: list[dict[str, Any]], given: list[dict[str, Any]], lines: bool) -> float:
    """1 - F-measure of the shapes, a shape matching one of the same label that overlaps it by half or more (for a
    line: that follows it closely)."""
    if not proposed and not given:
        return 0.0
    if lines:
        score = lambda p, g: _line_closeness(p["points"], g["points"])  # noqa: E731
    else:
        masks = {id(x): _mask(x["points"]) for x in (*proposed, *given)}
        score = lambda p, g: _overlap(masks[id(p)], masks[id(g)])  # noqa: E731
    free = list(given)
    hits = 0
    for p in proposed:
        best, best_score = None, 0.5 - 1e-9
        for g in free:
            if g["label_id"] != p["label_id"]:
                continue
            value = score(p, g)
            if value > best_score:
                best, best_score = g, value
        if best is not None:
            free.remove(best)
            hits += 1
    if hits == 0:
        return 1.0
    precision, recall = hits / len(proposed), hits / len(given)
    return 1 - 2 * precision * recall / (precision + recall)


def _keypoints_effort(proposed: list[dict[str, Any]], given: list[dict[str, Any]]) -> float:
    """The points of an instance, by label: one is kept when it is still within `POINT_TOLERANCE` and as visible;
    a point that one side has and the other has not, or that moved, counts against the proposal."""
    before = {(k["instance"], k["label_id"]): k for k in proposed}
    after = {(k["instance"], k["label_id"]): k for k in given}
    keys = before.keys() | after.keys()
    if not keys:
        return 0.0
    kept = sum(
        1
        for key in keys
        if key in before
        and key in after
        and math.dist((before[key]["x"], before[key]["y"]), (after[key]["x"], after[key]["y"])) <= POINT_TOLERANCE
        and bool(before[key].get("occluded")) == bool(after[key].get("occluded"))
    )
    return 1 - kept / len(keys)


def _column_effort(proposed: dict[str, Any] | None, given: dict[str, Any] | None) -> float:
    """The part of the fields of a column (role, type, formats, unit, description) that differ."""
    before, after = _column(proposed), _column(given)
    if before is None or after is None or before[0] != after[0]:
        return 1.0
    return sum(1 for a, b in zip(before[1:], after[1:], strict=True) if a != b) / len(COLUMN_FIELDS)


def _regions_effort(proposed: list[dict[str, Any]], given: list[dict[str, Any]], text: bool) -> float:
    """1 - F-measure of the stretches. A stretch of the model is kept when one of the person overlaps it by half or more
    in time (and has the same label, unless it is a transcription). In a transcription a kept stretch counts as much as
    its text is like the one it became."""
    if not proposed and not given:
        return 0.0
    free = list(given)
    hits = 0.0
    for p in proposed:
        span = (float(p["start"]), float(p["end"]))
        best, best_overlap = None, 0.5 - 1e-9
        for g in free:
            if not text and set(g.get("label_ids") or []) != set(p.get("label_ids") or []):
                continue
            overlap = _iou(span, (float(g["start"]), float(g["end"])))
            if overlap > best_overlap:
                best, best_overlap = g, overlap
        if best is not None:
            free.remove(best)
            same = SequenceMatcher(None, (p.get("text") or "").strip(), (best.get("text") or "").strip()).ratio()
            hits += same if text else 1.0
    if hits == 0:
        return 1.0
    precision, recall = hits / len(proposed), hits / len(given)
    return 1 - 2 * precision * recall / (precision + recall)


def _box_at(frames: list[dict[str, Any]], t: float) -> tuple[float, ...] | None:
    """Where the object is at `t`: held from its first keyframe, moved in a straight line between two keyframes where
    it is seen, hidden from a keyframe that says `outside`, and before the first one."""
    before = [f for f in frames if float(f["t"]) <= t]
    if not before:
        return None
    last = before[-1]
    if last.get("outside"):
        return None
    after = [f for f in frames if float(f["t"]) > t]
    if not after or after[0].get("outside"):
        return tuple(float(v) for v in last["box"])
    span = float(after[0]["t"]) - float(last["t"])
    k = (t - float(last["t"])) / span if span else 0.0
    return tuple(float(a) + (float(b) - float(a)) * k for a, b in zip(last["box"], after[0]["box"], strict=True))


def _box_overlap(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    w = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = w * h
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def _track_closeness(p: dict[str, Any], g: dict[str, Any]) -> float:
    """How alike two tracks are: the mean overlap of their boxes at the times of the keyframes of both (an object
    seen by one and hidden for the other counts for nothing)."""
    pf = sorted(p["keyframes"], key=lambda k: float(k["t"]))
    gf = sorted(g["keyframes"], key=lambda k: float(k["t"]))
    times = sorted({float(k["t"]) for k in (*pf, *gf)})
    total = 0.0
    for t in times:
        a, b = _box_at(pf, t), _box_at(gf, t)
        total += 1.0 if a is None and b is None else 0.0 if a is None or b is None else _box_overlap(a, b)
    return total / len(times) if times else 0.0


def _tracks_effort(proposed: list[dict[str, Any]], given: list[dict[str, Any]]) -> float:
    """1 - F-measure of the tracks, a track matching one of the same label whose boxes overlap it by half or more
    through the video."""
    if not proposed and not given:
        return 0.0
    free = list(given)
    hits = 0
    for p in proposed:
        best, best_score = None, 0.5 - 1e-9
        for g in free:
            if g["label_id"] != p["label_id"]:
                continue
            value = _track_closeness(p, g)
            if value > best_score:
                best, best_score = g, value
        if best is not None:
            free.remove(best)
            hits += 1
    if hits == 0:
        return 1.0
    precision, recall = hits / len(proposed), hits / len(given)
    return 1 - 2 * precision * recall / (precision + recall)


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
    if task_type == "regression" or task_type.endswith("_rating"):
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
    elif task_type in ("image_detection", "image_segmentation", "image_polyline"):
        score = _shapes_effort(
            proposal.get("objects") or [], answer.get("objects") or [], task_type == "image_polyline"
        )
    elif task_type == "image_keypoints":
        score = _keypoints_effort(proposal.get("keypoints") or [], answer.get("keypoints") or [])
    elif task_type in ("audio_segments", "audio_transcription", "video_segments", "timeseries_segments"):
        score = _regions_effort(
            proposal.get("regions") or [], answer.get("regions") or [], task_type == "audio_transcription"
        )
    elif task_type == "video_tracking":
        score = _tracks_effort(proposal.get("tracks") or [], answer.get("tracks") or [])
    elif task_type == "column_schema":
        score = _column_effort(proposal.get("column"), answer.get("column"))
    elif task_type == "text_to_text":
        score = _texts_effort(proposal.get("captions") or [], answer.get("captions") or [])
    elif task_type.endswith("_caption"):
        score = _captions_effort(proposal.get("captions") or [], answer.get("captions") or [])
    elif task_type.endswith("_classification") and (proposal.get("labels") or answer.get("labels")):
        score = _labels_effort(proposal.get("labels") or [], answer.get("labels") or [])
    else:
        score = 1.0  # a label: it is the same or it is not
    return min(1.0, max(score, 1e-6))
