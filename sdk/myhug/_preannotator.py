"""What the blocking `serve` and the asyncio `aserve` share: the items to read, the results to give, the helpers that
build them, and the checks that a result is of the right shape for its task. Nothing here talks to the server."""

import asyncio
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import urlopen

from myhug._models import AppSchemasPreannotationClaimOut, ClaimItemOut

# What a preannotator can answer for now (what the platform takes as a proposal).
TASK_TYPES = (
    "classification",
    "ner",
    "qa",
    "row_label",
    "regression",
    "cell_review",
    "text_to_text",
    "preference",
    "image_classification",
    "image_caption",
    "image_vqa",
    "image_detection",
    "image_segmentation",
    "image_polyline",
    "image_keypoints",
    "column_schema",
    "audio_classification",
    "audio_caption",
    "audio_segments",
    "audio_transcription",
    "video_classification",
    "video_caption",
    "video_segments",
    "video_tracking",
    "timeseries_classification",
    "timeseries_caption",
    "timeseries_segments",
    "image_rating",
    "audio_rating",
    "video_rating",
    "timeseries_rating",
)
RATING = ("image_rating", "audio_rating", "video_rating", "timeseries_rating")
INTERACTIVE_TYPES = ("image_detection", "image_segmentation")  # what a click can outline
CHOOSING = ("image_classification", "audio_classification", "video_classification", "timeseries_classification")
CAPTIONING = ("image_caption", "audio_caption", "video_caption", "timeseries_caption")
REGIONAL = ("audio_segments", "audio_transcription", "video_segments", "timeseries_segments")
SHAPES = ("image_detection", "image_segmentation", "image_polyline")
MAX_INSTANCES = 100
PARAM_TYPES = ("string", "integer", "number", "boolean", "choice")
PAYLOAD_KEYS = {
    "label_id",
    "reason",
    "value",
    "spans",
    "pairs",
    "cells",
    "labels",
    "captions",
    "objects",
    "keypoints",
    "column",
    "regions",
    "tracks",
}
MAX_ERROR = 2000
MAX_CAPTIONS = 10
READ_TIMEOUT = 60.0


class InvalidResult(ValueError):
    """A result that the platform would not take, with the item it is for."""


@dataclass(frozen=True)
class Image:
    """The image of an item: where to read it, and what is known of it. `url` is a signed address of the storage that
    opens this image for a while: `read()` fetches it (the bytes of the file), with no token."""

    url: str
    path: str = ""
    content_type: str = ""
    width: int | None = None
    height: int | None = None
    local: bool = field(default=False, repr=False)  # a file of this machine, made for a trial

    def read(self) -> bytes:
        """The bytes of the file (a PNG, a JPEG...). Only an `http` or `https` address is read, and a file of this
        machine only when it was given by you for a trial."""
        scheme = urlsplit(self.url).scheme
        if scheme not in ("http", "https") and not (self.local and scheme == "file"):
            raise ValueError(f"An image is read from an http address, not {scheme or 'this'!r}")
        with urlopen(self.url, timeout=READ_TIMEOUT) as answer:  # noqa: S310 - the scheme is checked above
            return answer.read()

    async def aread(self) -> bytes:
        """`read`, without holding the event loop."""
        return await asyncio.to_thread(self.read)

    def fractions(self, points: Iterable[Sequence[float]]) -> list[tuple[float, float]]:
        """Points in pixels `(x, y)` as fractions of the image, which is what a shape is made of. Needs the size."""
        if not self.width or not self.height:
            raise ValueError("The size of this image is not known: give the points as fractions")
        return [(x / self.width, y / self.height) for x, y in points]

    @classmethod
    def of_file(cls, path: str | Path) -> "Image":
        """An image of this machine, for a trial (`dry_run`)."""
        found = Path(path).resolve()
        return cls(found.as_uri(), found.name, local=True)


@dataclass(frozen=True)
class Media:
    """The sound or the video of an item: where to read it, and what is known of it. `url` is a signed address of the
    storage that opens this file for a while: `read()` fetches it (the bytes of the file, a WAV, an MP4...), with no
    token. Times are in seconds from the start."""

    url: str
    path: str = ""
    content_type: str = ""
    duration_s: float = 0.0
    sample_rate: int | None = None
    channels: int | None = None
    fps: float | None = None
    width: int | None = None
    height: int | None = None
    local: bool = field(default=False, repr=False)  # a file of this machine, made for a trial

    def read(self) -> bytes:
        """The bytes of the file. Only an `http` or `https` address is read, and a file of this machine only when it
        was given by you for a trial."""
        scheme = urlsplit(self.url).scheme
        if scheme not in ("http", "https") and not (self.local and scheme == "file"):
            raise ValueError(f"A sound or a video is read from an http address, not {scheme or 'this'!r}")
        with urlopen(self.url, timeout=READ_TIMEOUT) as answer:  # noqa: S310 - the scheme is checked above
            return answer.read()

    async def aread(self) -> bytes:
        """`read`, without holding the event loop."""
        return await asyncio.to_thread(self.read)

    @classmethod
    def of_file(cls, path: str | Path, duration_s: float = 0.0) -> "Media":
        """A sound or a video of this machine, for a trial (`dry_run`). Give its duration if the trial checks regions
        against it."""
        found = Path(path).resolve()
        return cls(found.as_uri(), found.name, duration_s=duration_s, local=True)


@dataclass(frozen=True)
class Series:
    """The series of an item: where to read its file, and what is known of it without reading it. `url` is a signed
    address of the storage that opens the file of the series for a while: `read()` fetches it (the bytes of the CSV or
    the Parquet file), with no token. Places in a series are points, counted from 0."""

    url: str
    path: str = ""
    content_type: str = ""
    key: str = ""
    points: int = 0
    time_column: str | None = None
    start: str | None = None
    end: str | None = None
    freq: str | None = None
    value_columns: tuple[Any, ...] = ()
    local: bool = field(default=False, repr=False)  # a file of this machine, made for a trial

    def read(self) -> bytes:
        """The bytes of the file. Only an `http` or `https` address is read, and a file of this machine only when it
        was given by you for a trial."""
        scheme = urlsplit(self.url).scheme
        if scheme not in ("http", "https") and not (self.local and scheme == "file"):
            raise ValueError(f"A series is read from an http address, not {scheme or 'this'!r}")
        with urlopen(self.url, timeout=READ_TIMEOUT) as answer:  # noqa: S310 - the scheme is checked above
            return answer.read()

    async def aread(self) -> bytes:
        """`read`, without holding the event loop."""
        return await asyncio.to_thread(self.read)

    @classmethod
    def of_file(cls, path: str | Path, points: int = 0) -> "Series":
        """A series of this machine, for a trial (`dry_run`). Give its number of points to check stretches."""
        found = Path(path).resolve()
        return cls(found.as_uri(), found.name, key=found.stem, points=points, local=True)


@dataclass(frozen=True)
class Click:
    """A click on the image, as fractions of it (0 to 1, the top left corner is 0, 0): on the object (`positive`),
    or off it, where the outline must not go."""

    x: float
    y: float
    positive: bool = True


@dataclass(frozen=True)
class Prompt:
    """What a person points at in an interactive call: clicks and/or a box `(x1, y1, x2, y2)`, as fractions of the
    image, and the label they chose, by name, if any."""

    clicks: tuple[Click, ...] = ()
    box: tuple[float, float, float, float] | None = None
    label: str | None = None

    @property
    def positives(self) -> list[Click]:
        return [c for c in self.clicks if c.positive]

    @property
    def negatives(self) -> list[Click]:
        return [c for c in self.clicks if not c.positive]

    def pixels(self, image: Image) -> "Prompt":
        """The same prompt in pixels of `image` (a model reads pixels). Needs the size of the image."""
        if not image.width or not image.height:
            raise ValueError("The size of this image is not known")
        w, h = image.width, image.height
        box = None if self.box is None else (self.box[0] * w, self.box[1] * h, self.box[2] * w, self.box[3] * h)
        return Prompt(tuple(Click(c.x * w, c.y * h, c.positive) for c in self.clicks), box, self.label)


@dataclass(frozen=True)
class Call:
    """An interactive call: one image and what the person points at, to answer in a few seconds."""

    id: str
    task: "PredictTask"
    image: Image
    prompt: Prompt


@dataclass(frozen=True)
class Column:
    """A column of a table, for a task that describes the columns: its name, what the files hold (`dtype`), what the
    dataset already says of it, and a few different values (never the whole table)."""

    name: str
    dtype: str = ""
    value_type: str = "text"
    description: str = ""
    values: tuple[str, ...] = ()


@dataclass(frozen=True)
class Item:
    """A row to do. A task on text gives `text`; a task on a table gives `columns` and `values`, and `row` is both. A
    task on images gives `image`; a task on sounds or videos gives `media`."""

    ref: str
    text: str | None = None
    columns: tuple[str, ...] | None = None
    values: tuple[Any, ...] | None = None
    split: str = ""
    row_index: int = 0
    image: Image | None = None
    column: Column | None = None
    media: Media | None = None
    series: Series | None = None

    @property
    def row(self) -> dict[str, Any]:
        """The cells of a row of a table by the name of their column (empty for a text)."""
        return dict(zip(self.columns or (), self.values or (), strict=False))

    @classmethod
    def of(cls, claimed: ClaimItemOut) -> "Item":
        return cls(
            ref=claimed.ref,
            text=claimed.text,
            columns=tuple(claimed.columns) if claimed.columns is not None else None,
            values=tuple(claimed.values) if claimed.values is not None else None,
            split=claimed.split,
            row_index=claimed.row_index,
            image=Image(
                claimed.image.url,
                claimed.image.path,
                claimed.image.content_type,
                claimed.image.width,
                claimed.image.height,
            )
            if claimed.image is not None
            else None,
            column=Column(
                claimed.column.name,
                claimed.column.dtype,
                claimed.column.value_type,
                claimed.column.description,
                tuple(claimed.column.values),
            )
            if claimed.column is not None
            else None,
            media=Media(
                claimed.media.url,
                claimed.media.path,
                claimed.media.content_type,
                claimed.media.duration_s,
                claimed.media.sample_rate,
                claimed.media.channels,
                claimed.media.fps,
                claimed.media.width,
                claimed.media.height,
            )
            if claimed.media is not None
            else None,
            series=Series(
                claimed.series.url,
                claimed.series.path,
                claimed.series.content_type,
                claimed.series.key,
                claimed.series.points,
                claimed.series.time_column,
                claimed.series.start.isoformat() if claimed.series.start else None,
                claimed.series.end.isoformat() if claimed.series.end else None,
                claimed.series.freq,
                tuple(claimed.series.value_columns),
            )
            if claimed.series is not None
            else None,
        )

    @classmethod
    def sample(
        cls, what: "str | Path | Image | Media | Series | Column | dict[str, Any] | Item", place: int = 0
    ) -> "Item":
        """An item for a trial: a text, a file of an image (a `Path`), an `Image`, a `Column`, a row
        (`{"column": value}`), or an item as it is."""
        if isinstance(what, Item):
            return what
        ref = f"trial:{place}"
        if isinstance(what, Column):
            return cls(ref=ref, split="trial", row_index=place, column=what)
        if isinstance(what, Media):
            return cls(ref=ref, split="trial", row_index=place, media=what)
        if isinstance(what, Series):
            return cls(ref=ref, split="trial", row_index=place, series=what)
        if isinstance(what, Path | Image):
            image = what if isinstance(what, Image) else Image.of_file(what)
            return cls(ref=ref, split="trial", row_index=place, image=image)
        if isinstance(what, str):
            return cls(ref=ref, text=what, split="trial", row_index=place)
        return cls(ref=ref, columns=tuple(what), values=tuple(what.values()), split="trial", row_index=place)


@dataclass(frozen=True)
class Result:
    """What a preannotator says of one item: the `payload` of an answer, how sure it is, or why it could not."""

    payload: dict[str, Any] = field(default_factory=dict)
    confidence: float | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def Failed(message: str) -> Result:  # noqa: N802 - written like a class: `return Failed("too long")`
    """This item could not be done. The others of its batch are not affected."""
    return Result(error=message)


class PredictTask:
    """The task a batch is for: its type, its labels, the parameters of the run, and the helpers that build a result
    without writing the JSON of an answer by hand. Labels are given by their **name**."""

    def __init__(
        self,
        type: str,
        labels: dict[str, str] | Iterable[str] = (),
        *,
        id: str = "",
        config: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> None:
        self.type = type
        self.id = id
        self.config = config or {}
        self.params = params or {}
        # By name: the id of the label. For a trial, an id is made up from the name.
        self.labels: dict[str, str] = (
            dict(labels) if isinstance(labels, dict) else {name: f"label:{name}" for name in labels}
        )

    def __repr__(self) -> str:
        return f"PredictTask({self.type!r}, labels={list(self.labels)})"

    def _id(self, name: str) -> str:
        if name not in self.labels:
            raise ValueError(f"The task has no label {name!r}: its labels are {', '.join(self.labels) or 'none'}")
        return self.labels[name]

    # ---- the helpers: one per kind of answer

    def label(self, name: str, *, confidence: float | None = None, reason: str | None = None) -> Result:
        """`classification`, `row_label` and the classification of an image, a sound or a video: the label."""
        payload: dict[str, Any] = {"label_id": self._id(name)}
        if reason:
            payload["reason"] = reason
        return Result(payload, confidence)

    def prefer(self, better: str, *, confidence: float | None = None, reason: str | None = None) -> Result:
        """`preference`: which of the two outputs is better, `"A"`, `"B"` or `"tie"`. `A` and `B` are the two output
        columns in the order of `task.config["output_columns"]`, whatever the order shown to the annotators."""
        if better not in ("A", "B", "tie"):
            raise ValueError(f"A preference is 'A', 'B' or 'tie', not {better!r}")
        return self.label(better, confidence=confidence, reason=reason)

    def multilabel(self, names: Iterable[str], *, confidence: float | None = None) -> Result:
        """`image_classification` of a task that allows several labels (`config["multiple"]`): the labels of the
        image, each once."""
        return Result({"labels": [self._id(name) for name in dict.fromkeys(names)]}, confidence)

    def describe(self, texts: Iterable[str], *, confidence: float | None = None) -> Result:
        """`image_caption`: one or several descriptions of the image, each a line of text."""
        return Result({"captions": [str(text) for text in texts]}, confidence)

    def write(self, texts: Iterable[str], *, confidence: float | None = None) -> Result:
        """`text_to_text`: the text the row should give (a translation, a summary…), or several acceptable ones; the
        first is the target. A task takes at most `task.config["max_answers"]` of them."""
        return Result({"captions": [str(text) for text in texts]}, confidence)

    def boxes(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`image_detection`: boxes, as fractions of the image (0 to 1, the top left corner is 0, 0):
        `(x1, y1, x2, y2, "label")`, or a dict with `box`, `label` and `reason`. A box is kept as its 4 corners. For
        pixels, `item.image.fractions([...])` does the division."""
        out = []
        for one in found:
            if isinstance(one, dict):
                box, name, reason = one["box"], one["label"], one.get("reason")
            else:
                *box, name = one
                reason = None
            if len(box) != 4:
                raise ValueError("A box is (x1, y1, x2, y2)")
            x1, y1, x2, y2 = box
            low_x, high_x, low_y, high_y = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
            out.append(
                _shape(self._id(name), [(low_x, low_y), (high_x, low_y), (high_x, high_y), (low_x, high_y)], reason)
            )
        return Result({"objects": out}, confidence)

    def polygons(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`image_segmentation` (and `image_detection` with free shapes): polygons of at least 3 points, as fractions
        of the image: `([(x, y), ...], "label")`, or a dict with `points`, `label` and `reason`."""
        return Result({"objects": [self._shape(one) for one in found]}, confidence)

    def lines(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`image_polyline`: lines of at least 2 points, as fractions of the image: `([(x, y), ...], "label")`, or a
        dict with `points`, `label` and `reason`."""
        return Result({"objects": [self._shape(one) for one in found]}, confidence)

    def segments(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`audio_segments` and `video_segments`: stretches with a label, in seconds from the start:
        `(start, end, "label")`, or a dict with `start`, `end`, `label`, and `track` (0 by default) and `reason`.
        They may overlap."""
        out = []
        for one in found:
            if isinstance(one, dict):
                start, end, name = one["start"], one["end"], one["label"]
                track, reason = one.get("track", 0), one.get("reason")
            else:
                start, end, name = one
                track, reason = 0, None
            out.append(_region(start, end, track, self._id(name), None, reason))
        return Result({"regions": out}, confidence)

    def transcript(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`audio_transcription`: stretches with their text, in seconds from the start: `(start, end, "text")`, or a
        dict with `start`, `end`, `text`, and `label` (a speaker, a language...), `track` and `reason`."""
        out = []
        for one in found:
            if isinstance(one, dict):
                start, end, text = one["start"], one["end"], one.get("text", "")
                name, track, reason = one.get("label"), one.get("track", 0), one.get("reason")
            else:
                start, end, text = one
                name, track, reason = None, 0, None
            out.append(_region(start, end, track, self._id(name) if name else None, str(text), reason))
        return Result({"regions": out}, confidence)

    def tracks(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`video_tracking`: the objects followed through a video, each `("label", [keyframes])` or a dict with
        `label`, `keyframes` and `reason`. A keyframe is `(t, (x1, y1, x2, y2))` or `(t, box, outside)`, or a dict with
        `t`, `box` and `outside`: `t` in seconds, the box in fractions of the frame, `outside` when the object is hidden
        from then on. The box is held, or moved in a straight line to the next one."""
        out = []
        for one in found:
            if isinstance(one, dict):
                name, frames, reason = one["label"], one["keyframes"], one.get("reason")
            else:
                name, frames = one
                reason = None
            made: dict[str, Any] = {"label_id": self._id(name), "keyframes": [_keyframe(f) for f in frames]}
            if reason:
                made["reason"] = reason
            out.append(made)
        return Result({"tracks": out}, confidence)

    def keypoints(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`image_keypoints`: the points of the instances (one person, one sign...), as fractions of the image:
        `(instance, "label", x, y)` or `(instance, "label", x, y, occluded)`, or a dict with those names. An instance
        has each of its points once."""
        out = []
        for one in found:
            if isinstance(one, dict):
                instance, name, x, y = one["instance"], one["label"], one["x"], one["y"]
                occluded = bool(one.get("occluded", False))
            else:
                instance, name, x, y, *rest = one
                occluded = bool(rest[0]) if rest else False
            out.append({"instance": instance, "label_id": self._id(name), "x": x, "y": y, "occluded": occluded})
        return Result({"keypoints": out}, confidence)

    def _shape(self, one: Sequence[Any] | dict[str, Any]) -> dict[str, Any]:
        if isinstance(one, dict):
            points, name, reason = one["points"], one["label"], one.get("reason")
        else:
            points, name = one
            reason = None
        return _shape(self._id(name), points, reason)

    def column(
        self,
        item: Item,
        *,
        type: str = "text",
        role: str | None = None,
        formats: Iterable[str] = (),
        unit: str | None = None,
        description: str = "",
        confidence: float | None = None,
    ) -> Result:
        """`column_schema`: what the column of the item is. `type` is one of `text`, `date`, `number`, `identifier`,
        `amount`; `role` is a label of the task (by name); `formats` are the forms its values take (a date format, a
        pattern, an example)."""
        if item.column is None:
            raise ValueError(
                "This item is not a column: task.column(item) describes the column of a column_schema item"
            )
        body: dict[str, Any] = {
            "name": item.column.name,
            "value_type": type,
            "formats": [str(f) for f in formats],
            "unit": unit,
            "description": description,
        }
        if role is not None:
            body["role_label_id"] = self._id(role)
        return Result({"column": body}, confidence)

    def value(self, number: float, *, confidence: float | None = None) -> Result:
        """`regression` or a rating (`image_rating`, `audio_rating`...): the number, on the scale of the task."""
        return Result({"value": number}, confidence)

    def entities(self, found: Iterable[Sequence[Any] | dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`ner`: passages of the text, by offsets of characters: `(start, end, "label")`,
        `(start, end, "label", value)` or a dict with `start`, `end`, `label`, and `value`, `reason`. The end is not
        in the passage, as in a slice."""
        spans = []
        for one in found:
            if isinstance(one, dict):
                start, end, name = one["start"], one["end"], one["label"]
                value, reason = one.get("value"), one.get("reason")
            else:
                start, end, name, *rest = one
                value = rest[0] if rest else None
                reason = None
            span: dict[str, Any] = {"start": start, "end": end, "label_id": self._id(name)}
            if value is not None:
                span["value"] = str(value)
            if reason:
                span["reason"] = reason
            spans.append(span)
        return Result({"spans": spans}, confidence)

    def answers(self, pairs: Iterable[dict[str, Any]], *, confidence: float | None = None) -> Result:
        """`qa`: `{"question": …, "answer": …}`, or `"answer_span": (start, end)` for a passage of the text, and
        `"sources": [(start, end)]`. `image_vqa`: `{"question": …, "answer": …}` only, an image has no passages."""
        out = []
        for pair in pairs:
            made: dict[str, Any] = {"question": pair["question"]}
            if pair.get("answer") is not None:
                made["answer"] = pair["answer"]
            if pair.get("answer_span") is not None:
                made["answer_span"] = _range(pair["answer_span"])
            if pair.get("sources"):
                made["sources"] = [_range(s) for s in pair["sources"]]
            if pair.get("reason"):
                made["reason"] = pair["reason"]
            out.append(made)
        return Result({"pairs": out}, confidence)

    def cells(self, found: Iterable[Sequence[Any]], *, confidence: float | None = None) -> Result:
        """`cell_review`: `(column, "issue label")` or `(column, "issue label", corrected_value)`."""
        cells = []
        for column, issue, *rest in found:
            cell: dict[str, Any] = {"column": column, "issue_label_id": self._id(issue)}
            if rest and rest[0] is not None:
                cell["corrected_value"] = str(rest[0])
            cells.append(cell)
        return Result({"cells": cells}, confidence)


def _shape(label_id: str, points: Iterable[Sequence[float]], reason: str | None) -> dict[str, Any]:
    made: dict[str, Any] = {"label_id": label_id, "points": [[x, y] for x, y in points]}
    if reason:
        made["reason"] = reason
    return made


def _keyframe(one: Sequence[Any] | dict[str, Any]) -> dict[str, Any]:
    if isinstance(one, dict):
        t, box, outside = one["t"], one["box"], bool(one.get("outside", False))
    else:
        t, box, *rest = one
        outside = bool(rest[0]) if rest else False
    return {"t": t, "box": list(box), "outside": outside}


def _region(
    start: float, end: float, track: int, label_id: str | None, text: str | None, reason: str | None
) -> dict[str, Any]:
    made: dict[str, Any] = {"start": start, "end": end, "track": track, "label_ids": [label_id] if label_id else []}
    if text is not None:
        made["text"] = text
    if reason:
        made["reason"] = reason
    return made


def _range(span: Sequence[int] | dict[str, int]) -> dict[str, int]:
    if isinstance(span, dict):
        return {"start": span["start"], "end": span["end"]}
    start, end = span
    return {"start": start, "end": end}


@dataclass(frozen=True)
class Param:
    """What a person may set when they ask it to work (`task.params` in `predict`, defaults filled in)."""

    name: str
    type: Any = "string"  # a name, or `str`, `int`, `float`, `bool`
    default: str | int | float | bool | None = None
    min: float | None = None
    max: float | None = None
    choices: tuple[str, ...] = ()
    description: str = ""

    def body(self) -> dict[str, Any]:
        kind = {str: "string", int: "integer", float: "number", bool: "boolean"}.get(self.type, self.type)
        if kind not in PARAM_TYPES:
            raise ValueError(f"The parameter {self.name!r} is of type {self.type!r}: {', '.join(PARAM_TYPES)}")
        out: dict[str, Any] = {"name": self.name, "type": kind, "description": self.description}
        for key in ("default", "min", "max"):
            if getattr(self, key) is not None:
                out[key] = getattr(self, key)
        if self.choices:
            out["choices"] = list(self.choices)
        return out


# ---- checking a result


def check(task: PredictTask, item: Item, result: Result) -> str | None:
    """Why the platform would not take this result, or None. The same rules as the server, as far as they can be told
    without the server (the server stays the judge)."""
    if result.confidence is not None and not (
        isinstance(result.confidence, int | float) and 0 <= result.confidence <= 1
    ):
        return "The confidence is between 0 and 1"
    payload = result.payload
    if extra := set(payload) - PAYLOAD_KEYS:
        return f"A payload has: {', '.join(sorted(PAYLOAD_KEYS))}. Not: {', '.join(sorted(extra))}"
    known = set(task.labels.values())
    if task.type in ("classification", "row_label", "preference"):
        if payload.get("label_id") not in known:
            return "A label of the task is needed: use task.label(name)"
    elif task.type in CHOOSING:
        return _check_image_labels(task, payload, known)
    elif task.type in CAPTIONING or task.type == "text_to_text":
        texts = payload.get("captions")
        most = MAX_CAPTIONS
        if task.type == "text_to_text":
            most = min(MAX_CAPTIONS, int(task.config.get("max_answers") or 1))
        if not isinstance(texts, list) or not 1 <= len(texts) <= most:
            if task.type == "text_to_text":
                return f"1 to {most} texts are needed: use task.write([...])"
            return f"1 to {most} descriptions are needed: use task.describe([...])"
        if any(not isinstance(t, str) or not t.strip() for t in texts):
            return "A description says something"
    elif task.type == "image_vqa":
        pairs = payload.get("pairs")
        if not isinstance(pairs, list) or not pairs or any(not str(p.get("question", "")).strip() for p in pairs):
            return "Questions with their answers are needed: use task.answers([...])"
        if any(p.get("answer_span") or p.get("sources") for p in pairs):
            return "An image has no passages: the answer is a text"
    elif task.type == "video_tracking":
        return _check_tracks(task, payload, known, item)
    elif task.type in REGIONAL:
        return _check_regions(task, payload, known, item)
    elif task.type == "column_schema":
        return _check_column(payload, known, item)
    elif task.type in SHAPES:
        return _check_shapes(task, payload, known)
    elif task.type == "image_keypoints":
        return _check_keypoints(payload, known)
    elif task.type == "regression" or task.type in RATING:
        number = payload.get("value")
        if isinstance(number, bool) or not isinstance(number, int | float) or not math.isfinite(number):
            return "A number is needed: use task.value(x)"
        low, high = task.config.get("min"), task.config.get("max")
        if (
            task.type in RATING
            and isinstance(low, int | float)
            and isinstance(high, int | float)
            and not low <= number <= high
        ):
            return f"The number lies within the scale: {low} to {high}"
    elif task.type == "ner":
        return _check_spans(payload.get("spans"), known, item)
    elif task.type == "qa":
        pairs = payload.get("pairs")
        if not isinstance(pairs, list) or any(not str(p.get("question", "")).strip() for p in pairs):
            return "Questions with their answers are needed: use task.answers([...])"
    elif task.type == "cell_review":
        cells = payload.get("cells")
        if not isinstance(cells, list):
            return "Cells are needed: use task.cells([...])"
        for cell in cells:
            if cell.get("issue_label_id") not in known:
                return "The issue of a cell is a label of the task"
            if item.columns is not None and cell.get("column") not in item.columns:
                return f"The row has no column {cell.get('column')!r}"
    else:
        return f"A preannotator does not answer {task.type} yet"
    return None


def _inside(x: Any, y: Any) -> bool:
    return all(isinstance(v, int | float) and not isinstance(v, bool) and 0 <= v <= 1 for v in (x, y))


def _check_shapes(task: PredictTask, payload: dict[str, Any], known: set[str]) -> str | None:
    objects = payload.get("objects")
    if not isinstance(objects, list):
        return "Shapes are needed: use task.boxes([...]), task.polygons([...]) or task.lines([...])"
    line = task.type == "image_polyline"
    fewest, most = (2 if line else 3), int(task.config.get("max_points", 500))
    if len(objects) > 500:
        return "An image has at most 500 shapes"
    for one in objects:
        if one.get("label_id") not in known:
            return "The label of a shape is a label of the task"
        points = one.get("points")
        if not isinstance(points, list) or not fewest <= len(points) <= most:
            return f"A {'line' if line else 'polygon'} has between {fewest} and {most} points"
        if any(not (isinstance(p, list | tuple) and len(p) == 2 and _inside(*p)) for p in points):
            return "The points of a shape are fractions of the image, between 0 and 1 (not pixels)"
    return None


def _check_keypoints(payload: dict[str, Any], known: set[str]) -> str | None:
    points = payload.get("keypoints")
    if not isinstance(points, list):
        return "Points are needed: use task.keypoints([...])"
    seen: set[tuple[Any, Any]] = set()
    for one in points:
        instance = one.get("instance")
        if one.get("label_id") not in known:
            return "The label of a point is a label of the task"
        if not (isinstance(instance, int) and not isinstance(instance, bool) and 0 <= instance < MAX_INSTANCES):
            return f"An instance is numbered from 0 to {MAX_INSTANCES - 1}"
        if not _inside(one.get("x"), one.get("y")):
            return "A point is a fraction of the image, between 0 and 1 (not pixels)"
        if (instance, one["label_id"]) in seen:
            return "An instance has each of its points once"
        seen.add((instance, one["label_id"]))
    return None


MIN_REGION = 0.05


def _check_tracks(task: PredictTask, payload: dict[str, Any], known: set[str], item: Item) -> str | None:
    tracks = payload.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        return "Objects followed are needed: use task.tracks([...])"
    if len(tracks) > 500:
        return "A video has at most 500 tracks"
    for one in tracks:
        if one.get("label_id") not in known:
            return "The label of a track is a label of the task"
        frames = one.get("keyframes")
        if not isinstance(frames, list) or not frames or len(frames) > 5000:
            return "A track has 1 to 5000 keyframes"
        seen: set[float] = set()
        for f in frames:
            t, box = f.get("t"), f.get("box")
            if not (isinstance(t, int | float) and not isinstance(t, bool) and math.isfinite(t) and t >= 0):
                return "A keyframe is at a time in seconds, 0 or after"
            if item.media is not None and item.media.duration_s and t > item.media.duration_s:
                return f"The keyframe at {t} s is after the end of the video, which lasts {item.media.duration_s} s"
            if t in seen:
                return "A track has one keyframe at a time"
            seen.add(t)
            ok = isinstance(box, list | tuple) and len(box) == 4 and all(_inside(v, v) for v in box)
            if not ok or not (box[0] < box[2] and box[1] < box[3]):  # type: ignore[index]
                return "A box is (x1, y1, x2, y2), fractions of the frame, the first corner before the second"
        if all(f.get("outside") for f in frames):
            return "A track has a keyframe where the object is seen"
    return None


def _check_regions(task: PredictTask, payload: dict[str, Any], known: set[str], item: Item) -> str | None:
    regions = payload.get("regions")
    if not isinstance(regions, list) or not regions:
        return "Stretches are needed: use task.segments([...]) or task.transcript([...])"
    text = task.type == "audio_transcription"
    series = task.type.startswith("timeseries")
    shortest, unit = (1, "point") if series else (MIN_REGION, "s")
    last = item.series.points - 1 if series and item.series is not None and item.series.points else None
    tracks = len(task.config.get("tracks") or [None])
    for one in regions:
        start, end = one.get("start"), one.get("end")
        if not all(isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) for v in (start, end)):
            return f"A stretch starts and ends at a number of {'points' if series else 'seconds'}"
        if start < 0 or end - start < shortest:
            return f"A stretch starts at 0 or after and lasts {shortest} {unit} at least, got {start}-{end}"
        if last is not None and end > last:
            return f"The stretch {start}-{end} ends after the series, whose last point is {last}"
        if item.media is not None and item.media.duration_s and end > item.media.duration_s:
            return f"The stretch {start}-{end} ends after the file, which lasts {item.media.duration_s} s"
        if not isinstance(one.get("track", 0), int) or not 0 <= one.get("track", 0) < tracks:
            return f"The track of a stretch is between 0 and {tracks - 1}"
        ids = one.get("label_ids") or []
        if len(ids) > 1 or any(i not in known for i in ids):
            return "A stretch has one label, of the task"
        if not text and (not ids or one.get("text")):
            return "A segment has a label and no text"
        if text and not (ids or str(one.get("text") or "").strip()):
            return "A stretch of a transcription has a text or a label"
    return None


VALUE_TYPES = ("text", "date", "number", "identifier", "amount")


def _check_column(payload: dict[str, Any], known: set[str], item: Item) -> str | None:
    column = payload.get("column")
    if not isinstance(column, dict):
        return "A description of the column is needed: use task.column(item, ...)"
    if item.column is not None and column.get("name") != item.column.name:
        return f"The description is of the column {item.column.name!r}"
    if column.get("role_label_id") is not None and column["role_label_id"] not in known:
        return "The role of a column is a label of the task"
    if column.get("value_type") not in VALUE_TYPES:
        return f"The type of a column is one of: {', '.join(VALUE_TYPES)}"
    formats = column.get("formats") or []
    if len(formats) > 20 or any(not isinstance(f, str) or not f.strip() or len(f) > 500 for f in formats):
        return "A column has at most 20 formats, each a text of at most 500 characters"
    if len(column.get("unit") or "") > 50:
        return "A unit has at most 50 characters"
    if len(column.get("description") or "") > 1000:
        return "A description has at most 1000 characters"
    return None


def _check_image_labels(task: PredictTask, payload: dict[str, Any], known: set[str]) -> str | None:
    if task.config.get("multiple"):
        labels = payload.get("labels")
        if not isinstance(labels, list) or not labels or any(i not in known for i in labels):
            return "This task allows several labels: use task.multilabel([...]), with labels of the task"
    elif payload.get("label_id") not in known:
        return "A label of the task is needed: use task.label(name)"
    return None


def _check_spans(spans: Any, known: set[str], item: Item) -> str | None:
    if not isinstance(spans, list):
        return "Passages are needed: use task.entities([...])"
    for span in spans:
        start, end = span.get("start"), span.get("end")
        if not (isinstance(start, int) and isinstance(end, int) and 0 <= start < end):
            return f"A passage runs from a start to a later end, got {start!r}-{end!r}"
        if item.text is not None and end > len(item.text):
            return f"The passage {start}-{end} ends after the text, which has {len(item.text)} characters"
        if span.get("label_id") not in known:
            return "The label of a passage is a label of the task"
    return None


def checked(task: PredictTask, items: Sequence[Item], outputs: Any) -> tuple[list[Result], list[str]]:
    """What `predict` gave, as one `Result` per item and in order (a dict is a payload), and the problems found.
    An item whose result is not valid is given as `Failed` with the reason: the others are not touched. Raises
    `InvalidResult` only when `predict` did not give one result for each item."""
    if not isinstance(outputs, list | tuple) or len(outputs) != len(items):
        got = len(outputs) if isinstance(outputs, list | tuple) else type(outputs).__name__
        raise InvalidResult(f"predict gives one result for each item: {len(items)} items, got {got}")
    results: list[Result] = []
    problems: list[str] = []
    for item, out in zip(items, outputs, strict=True):
        result = Result(dict(out)) if isinstance(out, dict) else out
        if not isinstance(result, Result):
            why = f"a Result is needed (task.label(...), Failed(...)), got {type(out).__name__}"
        else:
            why = check(task, item, result) if result.ok else None
        if why:
            problems.append(f"{item.ref}: {why}")
            result = Failed(f"The result is not valid: {why}")
        results.append(result)
    return results, problems


# ---- interactive calls


def check_outline(points: Any) -> str | None:
    """Why the platform would not take this polygon, or None: at least 3 points, as fractions of the image."""
    if not isinstance(points, list | tuple) or len(points) < 3:
        return "A polygon has at least 3 points"
    for p in points:
        if not (isinstance(p, list | tuple) and len(p) == 2 and _inside(*p)):
            return "The points of a polygon are fractions of the image, between 0 and 1 (not pixels)"
    return None


def parse_call(raw: Any) -> Call | None:
    """The call that `calls/claim` gave, or None when there is none."""
    if not raw or not raw.get("id") or not raw.get("image"):
        return None
    labels = {label["name"]: label["id"] for label in raw.get("labels", [])}
    names = {i: n for n, i in labels.items()}
    task = PredictTask(raw["task"]["type"], labels, id=str(raw["task"]["id"]), config=raw["task"].get("config") or {})
    image = raw["image"]
    prompt = raw.get("prompt") or {}
    box = prompt.get("box")
    return Call(
        str(raw["id"]),
        task,
        Image(
            image["url"], image.get("path", ""), image.get("content_type", ""), image.get("width"), image.get("height")
        ),
        Prompt(
            tuple(Click(p["x"], p["y"], p.get("positive", True)) for p in prompt.get("points") or []),
            tuple(box) if box else None,
            names.get(str(prompt.get("label_id"))) if prompt.get("label_id") else None,
        ),
    )


def answer_of(outline: Any) -> dict[str, Any]:
    """The body of the answer to a call: the polygon, or why there is none (`Failed("...")`, or a polygon that is not
    valid)."""
    if isinstance(outline, Result):
        return {"error": (outline.error or "It could not outline it")[:500]}
    if why := check_outline(outline):
        return {"error": f"The polygon is not valid: {why}"[:500]}
    return {"points": [[float(x), float(y)] for x, y in outline]}


# ---- what the server gives and takes


@dataclass(frozen=True)
class Batch:
    lease: str
    task: PredictTask
    items: list[Item]


def parse_claim(raw: Any) -> Batch | None:
    """The batch of a `claim`, or None when there is no work."""
    claim = AppSchemasPreannotationClaimOut.model_validate(raw)
    if claim.lease is None or claim.task is None or not claim.items:
        return None
    labels = {label.name: str(label.id) for label in claim.labels}
    task = PredictTask(claim.task.type, labels, id=str(claim.task.id), config=claim.task.config, params=claim.params)
    return Batch(str(claim.lease), task, [Item.of(i) for i in claim.items])


def results_body(lease: str, items: Sequence[Item], results: Sequence[Result]) -> dict[str, Any]:
    """The body of `results`: a proposal for each item that was done, a failure for each one that could not be."""
    proposals: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for item, result in zip(items, results, strict=True):
        if result.ok:
            proposal: dict[str, Any] = {"split": item.split, "row_index": item.row_index, "payload": result.payload}
            if result.confidence is not None:
                proposal["confidence"] = result.confidence
            proposals.append(proposal)
        else:
            message = (result.error or "")[:MAX_ERROR]
            failures.append({"split": item.split, "row_index": item.row_index, "message": message})
    return {"lease": lease, "proposals": proposals, "failures": failures}


def failing(items: Sequence[Item], error: BaseException | str) -> list[Result]:
    """Every item of a batch failed for the same reason (`predict` raised, or gave what cannot be used)."""
    why = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
    return [Failed(why[:MAX_ERROR]) for _ in items]


@dataclass
class Served:
    """What `serve` did before it stopped."""

    batches: int = 0
    proposals: int = 0
    failures: int = 0
    lost: int = 0  # batches whose results the server no longer wanted (the lease ended)

    def add(self, results: Sequence[Result]) -> None:
        self.batches += 1
        self.proposals += sum(r.ok for r in results)
        self.failures += sum(not r.ok for r in results)
