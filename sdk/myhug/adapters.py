"""Calling a model for each kind of task, so that nobody writes the glue.

The platform runs no model and the SDK depends on none: an adapter takes **your function** (which calls CLIP, YOLO, an
LLM...) and gives what `predict(task, items)` must give, one result for each item. An item that goes wrong (the model
raises, says a label the task has not) is `Failed("why")` and the rest of the batch is kept.

    class Zero(Preannotator):
        name = "ada/clip"
        task_types = ("image_classification",)
        modalities = ("image",)

        def setup(self):
            self.classify = ZeroShot(my_clip_scores)       # my_clip_scores(image_bytes, prompts) -> probabilities

        def predict(self, task, items):
            return self.classify(task, items)

| family | adapter | your function |
|---|---|---|
| CLIP, SigLIP | `ZeroShot` | `score(image: bytes, prompts: list[str]) -> list[float]` |
| Grounding DINO, OWL-ViT | `Grounding` | `detect(image: bytes, prompts: list[str]) -> [(box, prompt, score)]` |
| YOLO, DETR (own classes) | `Detector` | `detect(image: bytes) -> [(box, class, score)]` |
| Mask2Former, SAM-like (own classes) | `Segmenter` | `segment(image: bytes) -> [(points, class, score)]` |
| an LLM | `LLM` | `complete(prompt: str) -> str` (the answer is JSON) |

A model that has its own classes is mapped to the labels of the task with a `ClassMap`: set it once, as a parameter of
the preannotator (`Param("classes", default="person=human, car=vehicle")`), and what maps to nothing is left out, and
said in the logs."""

import json
import logging
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from myhug._preannotator import Failed, Item, PredictTask, Result

log = logging.getLogger("myhug.adapters")

__all__ = ["LLM", "ClassMap", "Detector", "Grounding", "Segmenter", "ZeroShot"]

IGNORED = "-"  # in a map of classes: this class is left out on purpose


class ClassMap:
    """The classes of a model, by the labels of a task. `"person=human, car=vehicle, bus=-"` (or a dict): a class goes
    to the label written after the `=`, `-` leaves it out. A class that is not written goes to the label of the same
    name (any case), or to nothing: it is left out, counted in `left_out` and said once in the logs."""

    def __init__(self, mapping: Mapping[str, str] | str | None = None, *, by_name: bool = True) -> None:
        self.mapping = self.parse(mapping) if isinstance(mapping, str) or mapping is None else dict(mapping)
        self.by_name = by_name
        self.left_out: Counter[str] = Counter()

    @staticmethod
    def parse(text: str | None) -> dict[str, str]:
        """`"person=human, car=vehicle"` as a dict. A class on its own (`"truck"`) goes to the label of that name."""
        out: dict[str, str] = {}
        for part in re.split(r"[,;\n]", text or ""):
            if not part.strip():
                continue
            name, sep, label = part.partition("=")
            out[name.strip()] = label.strip() if sep else name.strip()
        return out

    def label(self, task: PredictTask, name: str) -> str | None:
        """The label of the task for a class of the model, or None when it is left out."""
        if (target := self.mapping.get(name)) is not None:
            if target != IGNORED and target not in task.labels:
                raise ValueError(f"The class {name!r} is mapped to {target!r}, which is not a label of the task")
            return None if target == IGNORED else target
        if self.by_name:
            by_case = {label.lower(): label for label in task.labels}
            if (found := by_case.get(name.lower())) is not None:
                return found
        if self.left_out[name] == 0:
            log.warning("the class %r of the model maps to no label of the task: it is left out", name)
        self.left_out[name] += 1
        return None


def _each(items: Sequence[Item], make: Callable[[Item], Result]) -> list[Result]:
    """One result for each item: an item that raises is `Failed`, and does not fail the others."""
    out: list[Result] = []
    for item in items:
        try:
            out.append(make(item))
        except Exception as error:  # noqa: BLE001 - what a model raises is not ours to know
            log.warning("%s: %s", item.ref, error)
            out.append(Failed(str(error) or type(error).__name__))
    return out


def _image(item: Item) -> bytes:
    if item.image is None:
        raise ValueError("This item has no image")
    return item.image.read()


def _fractions(item: Item, points: Iterable[Sequence[float]], pixels: bool) -> list[tuple[float, float]]:
    if not pixels:
        return [(x, y) for x, y in points]
    if item.image is None:
        raise ValueError("This item has no image")
    return item.image.fractions(points)


def _mean(scores: Sequence[float]) -> float | None:
    return min(1.0, max(0.0, sum(scores) / len(scores))) if scores else None


# ---- images


class ZeroShot:
    """`image_classification` with CLIP, SigLIP... : the names of the labels are the prompts. `score(image, prompts)`
    gives one probability for each prompt (they should add up to 1: a softmax over the prompts). One label: the most
    likely one. A task that allows several: the labels at `threshold` or more (and at least the most likely one)."""

    def __init__(
        self,
        score: Callable[[bytes, list[str]], Sequence[float]],
        *,
        template: str = "a photo of {}",
        threshold: float = 0.5,
    ) -> None:
        self.score, self.template, self.threshold = score, template, threshold

    def __call__(self, task: PredictTask, items: Sequence[Item]) -> list[Result]:
        names = list(task.labels)
        prompts = [self.template.format(name) for name in names]
        return _each(items, lambda item: self._one(task, item, names, prompts))

    def _one(self, task: PredictTask, item: Item, names: list[str], prompts: list[str]) -> Result:
        if not names:
            raise ValueError("The task has no label")
        scores = list(self.score(_image(item), prompts))
        if len(scores) != len(names):
            raise ValueError(f"The model gave {len(scores)} scores for {len(names)} prompts")
        best = max(range(len(names)), key=lambda i: scores[i])
        if task.config.get("multiple"):
            chosen = [n for n, s in zip(names, scores, strict=True) if s >= self.threshold] or [names[best]]
            return task.multilabel(chosen, confidence=_mean([scores[names.index(n)] for n in chosen]))
        return task.label(names[best], confidence=min(1.0, max(0.0, scores[best])))


class Grounding:
    """`image_detection` with a model that is told what to look for (Grounding DINO, OWL-ViT): the labels are the
    prompts. `detect(image, prompts)` gives `(box, prompt, score)`: the box is `(x1, y1, x2, y2)` in pixels (or
    fractions with `pixels=False`), the prompt is the one it found. What is below `threshold` is left out."""

    def __init__(
        self,
        detect: Callable[[bytes, list[str]], Iterable[tuple[Sequence[float], str, float]]],
        *,
        template: str = "{}",
        threshold: float = 0.0,
        pixels: bool = True,
    ) -> None:
        self.detect, self.template, self.threshold, self.pixels = detect, template, threshold, pixels

    def __call__(self, task: PredictTask, items: Sequence[Item]) -> list[Result]:
        prompts = {self.template.format(name): name for name in task.labels}
        return _each(items, lambda item: self._one(task, item, prompts))

    def _one(self, task: PredictTask, item: Item, prompts: dict[str, str]) -> Result:
        found, kept = [], []
        for box, prompt, score in self.detect(_image(item), list(prompts)):
            name = prompts.get(prompt) or (prompt if prompt in task.labels else None)
            if name is None or score < self.threshold:
                continue
            (x1, y1), (x2, y2) = _fractions(item, [box[:2], box[2:]], self.pixels)
            found.append((x1, y1, x2, y2, name))
            kept.append(score)
        return task.boxes(found, confidence=_mean(kept))


class Detector:
    """`image_detection` with a detector that has its own classes (YOLO, DETR): `detect(image)` gives
    `(box, class, score)`, and the `classes` (a `ClassMap`, or the text of one) say which label of the task each class
    is. A class that maps to nothing is left out. Boxes are in pixels (or fractions with `pixels=False`)."""

    def __init__(
        self,
        detect: Callable[[bytes], Iterable[tuple[Sequence[float], str, float]]],
        classes: ClassMap | str | None = None,
        *,
        threshold: float = 0.0,
        pixels: bool = True,
    ) -> None:
        self.detect, self.threshold, self.pixels = detect, threshold, pixels
        self.classes = classes if isinstance(classes, ClassMap) else ClassMap(classes)

    def __call__(self, task: PredictTask, items: Sequence[Item]) -> list[Result]:
        return _each(items, lambda item: self._one(task, item))

    def _one(self, task: PredictTask, item: Item) -> Result:
        found, kept = [], []
        for box, name, score in self.detect(_image(item)):
            label = self.classes.label(task, name)
            if label is None or score < self.threshold:
                continue
            (x1, y1), (x2, y2) = _fractions(item, [box[:2], box[2:]], self.pixels)
            found.append((x1, y1, x2, y2, label))
            kept.append(score)
        return task.boxes(found, confidence=_mean(kept))


class Segmenter:
    """`image_segmentation` (or `image_polyline`) with a model that has its own classes (Mask2Former...):
    `segment(image)` gives `(points, class, score)`, the points being the outline in pixels (or fractions with
    `pixels=False`), at least 3 of them (2 for a line)."""

    def __init__(
        self,
        segment: Callable[[bytes], Iterable[tuple[Sequence[Sequence[float]], str, float]]],
        classes: ClassMap | str | None = None,
        *,
        threshold: float = 0.0,
        pixels: bool = True,
    ) -> None:
        self.segment, self.threshold, self.pixels = segment, threshold, pixels
        self.classes = classes if isinstance(classes, ClassMap) else ClassMap(classes)

    def __call__(self, task: PredictTask, items: Sequence[Item]) -> list[Result]:
        return _each(items, lambda item: self._one(task, item))

    def _one(self, task: PredictTask, item: Item) -> Result:
        found, kept = [], []
        for points, name, score in self.segment(_image(item)):
            label = self.classes.label(task, name)
            if label is None or score < self.threshold:
                continue
            found.append((_fractions(item, points, self.pixels), label))
            kept.append(score)
        return (
            task.lines(found, confidence=_mean(kept))
            if task.type == "image_polyline"
            else task.polygons(found, confidence=_mean(kept))
        )


# ---- an LLM


class LLM:
    """Text and tables with a language model. `complete(prompt)` gives its answer as text, which must hold a JSON
    object (a fence of code around it is fine). The adapter writes the prompt for the task (its labels and what they
    mean), reads the answer and builds the result: `classification` and `row_label` (a label), `ner` (the passages are
    found in the text, so the model need not count characters), `qa` (the answers, with their passage when they are
    one) and `cell_review` (the cells flagged). `instructions` is added to every prompt."""

    def __init__(self, complete: Callable[[str], str], *, instructions: str = "") -> None:
        self.complete, self.instructions = complete, instructions

    def __call__(self, task: PredictTask, items: Sequence[Item]) -> list[Result]:
        if task.type not in ("classification", "row_label", "ner", "qa", "cell_review"):
            raise ValueError(f"The LLM adapter does not answer {task.type}")
        return _each(items, lambda item: self._one(task, item))

    def _one(self, task: PredictTask, item: Item) -> Result:
        reply = _json(self.complete(self.prompt(task, item)))
        if task.type in ("classification", "row_label"):
            return task.label(_known(task, reply.get("label")))
        if task.type == "ner":
            return task.entities(_entities(task, item.text or "", reply.get("entities") or []))
        if task.type == "qa":
            return task.answers(_pairs(item.text or "", reply.get("pairs") or []))
        cells = [
            (
                c["column"],
                _known(task, c.get("issue")),
                *([c["corrected_value"]] if c.get("corrected_value") is not None else []),
            )
            for c in reply.get("cells") or []
        ]
        return task.cells(cells)

    def prompt(self, task: PredictTask, item: Item) -> str:
        """The prompt of an item: what it is asked, the labels, the text or the row, and the shape of the answer."""
        labels = "\n".join(f"- {name}" for name in task.labels)
        if item.text is not None:
            what = f"Text:\n{item.text}"
        else:
            what = "Row:\n" + json.dumps(item.row, ensure_ascii=False, default=str)
        one_label = 'Choose exactly one label. Answer with JSON: {"label": "<label>"}'
        shape = {
            "classification": one_label,
            "row_label": one_label,
            "ner": "Find the passages. Answer with JSON: "
            '{"entities": [{"text": "<passage copied exactly>", "label": "<label>"}]}',
            "qa": "Ask questions that the text answers. Answer with JSON: "
            '{"pairs": [{"question": "...", "answer": "..."}]}',
            "cell_review": "Flag the cells that are wrong, with the issue (a label). Answer with JSON: "
            '{"cells": [{"column": "<column>", "issue": "<label>", "corrected_value": "<optional>"}]}',
        }[task.type]
        return "\n\n".join(
            part for part in (self.instructions, f"Labels:\n{labels}" if labels else "", what, shape) if part
        )


def _json(text: str) -> dict[str, Any]:
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        raise ValueError("The model did not answer with JSON")
    try:
        found = json.loads(body[start : end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"The model's JSON is not valid: {error.msg}") from error
    if not isinstance(found, dict):
        raise ValueError("The model did not answer with a JSON object")
    return found


def _known(task: PredictTask, name: Any) -> str:
    if not isinstance(name, str) or name not in task.labels:
        raise ValueError(f"The model said {name!r}, which is not a label of the task: {', '.join(task.labels)}")
    return name


def _entities(task: PredictTask, text: str, found: list[dict[str, Any]]) -> list[tuple[int, int, str]]:
    """The passages the model copied, put at their place in the text (each place once, a passage may be many times)."""
    out: list[tuple[int, int, str]] = []
    taken: list[tuple[int, int]] = []
    for one in found:
        passage, name = one.get("text"), one.get("label")
        if not isinstance(passage, str) or not passage or name not in task.labels:
            log.warning("a passage of the model is left out: %r (%r)", passage, name)
            continue
        for match in re.finditer(re.escape(passage), text):
            span = match.span()
            if not any(span[0] < b and a < span[1] for a, b in taken):
                taken.append(span)
                out.append((span[0], span[1], name))
    return sorted(out)


def _pairs(text: str, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for one in found:
        pair: dict[str, Any] = {"question": str(one.get("question", "")), "answer": str(one.get("answer", ""))}
        place = text.find(pair["answer"]) if pair["answer"] else -1
        if place >= 0:
            pair["answer_span"] = (place, place + len(pair["answer"]))
        out.append(pair)
    return out
