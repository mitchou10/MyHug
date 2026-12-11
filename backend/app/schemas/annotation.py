import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import AnnotationLabel, Proposal
from app.services.annotations import (
    AnswerView,
    CellInput,
    KeyframeInput,
    KeypointInput,
    LabelInput,
    ObjectInput,
    PairInput,
    Progress,
    RegionInput,
    RowsToAnnotate,
    ScaleInput,
    SpanInput,
    TaskSummary,
    TaskView,
    TrackInput,
)

Name = Annotated[str, Field(min_length=1, max_length=100)]
Description = Annotated[str, Field(max_length=1000)]
Kind = Literal["entity", "semantic"]
ValueType = Literal["text", "date", "number", "identifier", "amount"]
# A format or an example: a short line. How many of them is the service's to say.
ShortText = Annotated[str, Field(max_length=500)]


class LabelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    description: Description = ""
    # Only for the extraction of entities. `kind`: a small unit (`entity`: a name, a date) or a meaning that is often
    # longer (`semantic`: an offence, a sentence). `formats`: how the normalized value is written, see `value_type`.
    kind: Kind = "entity"
    value_type: ValueType = "text"
    formats: list[ShortText] = Field(default_factory=list, max_length=20)
    examples: list[ShortText] = Field(default_factory=list, max_length=20)

    def to_input(self) -> LabelInput:
        return LabelInput(
            self.name, self.description, self.kind, self.value_type, tuple(self.formats), tuple(self.examples)
        )


class LabelPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    description: Description | None = None
    kind: Kind | None = None
    value_type: ValueType | None = None
    formats: list[ShortText] | None = Field(None, max_length=20)
    examples: list[ShortText] | None = Field(None, max_length=20)


class LabelOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    position: int
    kind: str
    value_type: str
    formats: list[str]
    examples: list[str]

    @classmethod
    def of(cls, label: AnnotationLabel) -> "LabelOut":
        return cls(
            id=label.id,
            name=label.name,
            description=label.description,
            position=label.position,
            kind=label.kind,
            value_type=label.value_type,
            formats=label.formats,
            examples=label.examples,
        )


class ScaleIn(BaseModel):
    """What a regression asks for: a number from `min` to `max`."""

    model_config = ConfigDict(extra="forbid")

    min: float = Field(allow_inf_nan=False)
    max: float = Field(allow_inf_nan=False)
    step: float = Field(1, allow_inf_nan=False, description="The size of one click: a number outside of it is accepted")
    unit: str | None = Field(None, max_length=100)
    min_label: str | None = Field(None, max_length=100)
    max_label: str | None = Field(None, max_length=100)

    def to_input(self) -> ScaleInput:
        return ScaleInput(self.min, self.max, self.step, self.unit, self.min_label, self.max_label)


class TaskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    type: Literal[
        "classification",
        "ner",
        "qa",
        "row_label",
        "regression",
        "cell_review",
        "column_schema",
        "image_classification",
        "image_caption",
        "image_vqa",
        "image_rating",
        "image_detection",
        "image_segmentation",
        "image_polyline",
        "image_keypoints",
        "audio_classification",
        "audio_caption",
        "audio_rating",
        "video_classification",
        "video_caption",
        "video_rating",
        "timeseries_classification",
        "timeseries_caption",
        "timeseries_rating",
        "audio_segments",
        "audio_transcription",
        "video_segments",
        "video_tracking",
        "timeseries_segments",
        "text_to_text",
        "preference",
    ] = Field(
        description="The kind of answer: a label, passages marked with labels, questions with their answers, a label "
        "for a whole row of a table, a number, or, on images, labels, descriptions, questions, shapes (detection, "
        "segmentation, lines) or points; on images, sounds, videos and series, labels, descriptions or a rating "
        "(a number on the scale of the task) of the whole element; for a text, the text a person writes "
        "for the row (`text_to_text`); for a prompt and two outputs, which of the two is better (`preference`). "
        "Others will come."
    )
    tracks: list[Name] | None = Field(
        None,
        max_length=16,
        description="A task of regions only: the names of its tracks, 1 to 16 (one called `Track 1` when not given)",
    )
    max_points: int | None = Field(
        None, ge=3, le=5000, description="A task of shapes only: the most points in one shape (500 when not given)"
    )
    multiple: bool = Field(
        False,
        description="A classification of images, sounds, videos or series only: an element may have several labels",
    )
    text_column: str | None = Field(
        None,
        min_length=1,
        max_length=200,
        description="The column that holds the text to annotate. Required for a text, none for a table.",
    )
    labels: list[LabelIn] = Field(
        default_factory=list, max_length=200, description="None for questions and answers, and for a regression"
    )
    scale: ScaleIn | None = Field(None, description="For a regression or a rating, and only for them")
    reference_column: str | None = Field(
        None,
        min_length=1,
        max_length=200,
        description="A text to text task only: a column with a reference text, shown next to the source to compare",
    )
    instruction: str | None = Field(
        None,
        max_length=1000,
        description="A text to text task or a preference only: what is asked, shown above each row",
    )
    max_answers: int | None = Field(
        None, ge=1, le=5, description="A text to text task only: how many texts a row takes (1 when not given)"
    )
    prompt_column: str | None = Field(
        None,
        min_length=1,
        max_length=200,
        description="A preference only: the column with what the two outputs answer (optional)",
    )
    output_columns: list[Annotated[str, Field(min_length=1, max_length=200)]] | None = Field(
        None,
        min_length=2,
        max_length=2,
        description="A preference only: the two columns that hold the outputs to compare, `A` then `B`",
    )
    criteria: list[Name] | None = Field(
        None,
        max_length=12,
        description="A preference only: what a person may say made the choice (accuracy, tone, safety...)",
    )


class TaskPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    status: Literal["open", "closed"] | None = None
    scale: ScaleIn | None = Field(
        None, description="Changes the scale of a regression or a rating: the values given stay"
    )
    instruction: str | None = Field(
        None, max_length=1000, description="Changes what a text to text task or a preference asks"
    )
    tracks: list[Name] | None = Field(
        None,
        max_length=16,
        description="Replaces the tracks of a task of regions. The regions of a removed track go to the first one.",
    )


class TaskOut(BaseModel):
    id: uuid.UUID
    dataset: str = Field(description="`owner/name` of the dataset")
    name: str
    type: str
    status: str
    config: dict
    labels: list[LabelOut]
    created_by_username: str
    created_at: datetime
    can_edit: bool
    can_annotate: bool

    @classmethod
    def from_view(cls, view: TaskView) -> "TaskOut":
        t = view.task
        return cls(
            id=t.id,
            dataset=f"{view.dataset.owner}/{view.dataset.name}",
            name=t.name,
            type=t.type,
            status=t.status,
            config=t.config,
            labels=[LabelOut.of(label) for label in view.labels],
            created_by_username=t.created_by_username,
            created_at=t.created_at,
            can_edit=view.can_edit,
            can_annotate=view.can_annotate,
        )


class Range(BaseModel):
    """A passage of the text, in **characters**: the first one, and the one after the last (the end is excluded)."""

    model_config = ConfigDict(extra="forbid")

    start: int = Field(ge=0)
    end: int = Field(ge=1)


class SpanIn(Range):
    label_id: uuid.UUID
    value: str | None = Field(None, max_length=1000, description="The normalized value, kept as it is written")
    reason: str | None = Field(None, max_length=2000)


class PairIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(max_length=2000)
    answer: str = Field("", max_length=4000, description="Typed by hand. Ignored when `answer_span` is given.")
    answer_span: Range | None = Field(None, description="The answer is this passage: the server copies it")
    sources: list[Range] = Field(default_factory=list, max_length=20, description="What supports the answer")
    reason: str | None = Field(None, max_length=2000)


Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class ObjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label_id: uuid.UUID
    points: list[tuple[Fraction, Fraction]] = Field(
        max_length=5000,
        description="[x, y] as fractions of the image, between 0 and 1: at least 3 for a polygon, 2 for a line",
    )
    reason: str | None = Field(None, max_length=2000)


class ObjectOut(BaseModel):
    label_id: uuid.UUID
    points: list[tuple[float, float]]
    reason: str | None


class RegionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float = Field(ge=0, le=1e9, allow_inf_nan=False, description="Seconds, or the place of a point")
    end: float = Field(ge=0, le=1e9, allow_inf_nan=False, description="After `start`, within the element")
    track: int = Field(0, ge=0, le=15)
    label_ids: list[uuid.UUID] = Field(default_factory=list, max_length=1, description="The label of a region")
    text: str | None = Field(None, max_length=5000, description="Transcription only")
    reason: str | None = Field(None, max_length=2000)


class RegionOut(BaseModel):
    start: float
    end: float
    track: int
    label_ids: list[uuid.UUID]
    text: str | None
    reason: str | None


class KeyframeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    t: float = Field(ge=0, le=1e9, allow_inf_nan=False, description="Seconds from the start of the video")
    box: list[Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]] = Field(
        min_length=4,
        max_length=4,
        description="`[x1, y1, x2, y2]`: fractions of the frame, the first corner before the second",
    )
    outside: bool = Field(False, description="The object left the frame: it is hidden from this time on")


class TrackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label_id: uuid.UUID
    keyframes: list[KeyframeIn] = Field(max_length=5000, description="At least one where the object is seen")
    reason: str | None = Field(None, max_length=2000)


class KeyframeOut(BaseModel):
    t: float
    box: list[float]
    outside: bool


class TrackOut(BaseModel):
    label_id: uuid.UUID
    keyframes: list[KeyframeOut]
    reason: str | None


class KeypointIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instance: int = Field(ge=0, le=99, description="Which person, sign... the point belongs to")
    label_id: uuid.UUID
    x: Fraction
    y: Fraction
    occluded: bool = False


class KeypointOut(BaseModel):
    instance: int
    label_id: uuid.UUID
    x: float
    y: float
    occluded: bool


class CellIn(BaseModel):
    """A cell flagged in a row: the column (by its name), what is wrong with it, and what it should be."""

    model_config = ConfigDict(extra="forbid")

    column: str = Field(min_length=1, max_length=255)
    issue_label_id: uuid.UUID
    corrected_value: str | None = Field(None, max_length=5000, description="Text: the right value may not be a number")
    reason: str | None = Field(None, max_length=2000)


class ColumnProposalIn(BaseModel):
    """What a model says a column of the table is (`column_schema`): the same fields as a description of a column."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255, description="The column: the one at the place of the row")
    role_label_id: uuid.UUID | None = None
    value_type: Literal["text", "date", "number", "identifier", "amount"] = "text"
    formats: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=20)
    unit: str | None = Field(None, max_length=50)
    description: str = Field("", max_length=1000)


class AnswerIn(BaseModel):
    """What a person says about a row. Which fields are used depends on the task: `label_id` for a classification,
    `spans` for an extraction, `pairs` for questions and answers. The server copies the passages from the text of the
    row and checks their offsets."""

    model_config = ConfigDict(extra="forbid")

    label_id: uuid.UUID | None = None
    reason: str | None = Field(None, max_length=2000)
    value: float | None = Field(None, allow_inf_nan=False, description="The number of a regression or a rating")
    spans: list[SpanIn] | None = Field(None, max_length=500)
    pairs: list[PairIn] | None = Field(None, max_length=50)
    cells: list[CellIn] | None = Field(None, max_length=1000, description="A review of cells: the cells flagged")
    labels: list[uuid.UUID] | None = Field(
        None, max_length=200, description="A classification of images that allows several labels"
    )
    captions: list[Annotated[str, Field(max_length=2000)]] | None = Field(
        None, max_length=10, description="The descriptions of an image"
    )
    objects: list[ObjectIn] | None = Field(
        None, max_length=500, description="The shapes drawn on an image: detection, segmentation or lines"
    )
    keypoints: list[KeypointIn] | None = Field(
        None, max_length=10000, description="The points of the instances of an image"
    )
    regions: list[RegionIn] | None = Field(
        None,
        max_length=20000,
        description="Segments and transcription: the stretches of a sound, a video or a series, in seconds or in "
        "points. They replace the ones given before.",
    )
    tracks: list[TrackIn] | None = Field(
        None,
        max_length=500,
        description="Tracking: the objects followed through a video, each with the keyframes of its box. They replace "
        "the ones given before. The box between two keyframes is worked out by the server.",
    )
    criteria: list[Name] | None = Field(
        None, max_length=12, description="A preference: the criteria of the task that made the choice"
    )
    status: Literal["draft", "submitted"] = "submitted"
    proposal_id: uuid.UUID | None = Field(
        None,
        description="This answer is about that proposal of a model. Send it with the answer you submit: the server "
        "compares the two, says whether you kept or corrected it, and records your decision (once).",
    )
    decision_ms: int | None = Field(None, ge=0, le=3_600_000, description="How long you took on the row")


class ProposalPayload(BaseModel):
    """What a model says of a row: the same fields as an answer (which are used depends on the task)."""

    model_config = ConfigDict(extra="forbid")

    label_id: uuid.UUID | None = None
    reason: str | None = Field(None, max_length=2000)
    value: float | None = Field(None, allow_inf_nan=False)
    spans: list[SpanIn] | None = Field(None, max_length=500)
    pairs: list[PairIn] | None = Field(None, max_length=50)
    cells: list[CellIn] | None = Field(None, max_length=1000)
    labels: list[uuid.UUID] | None = Field(
        None, max_length=200, description="An image that allows several labels (`image_classification`, `multiple`)"
    )
    captions: list[Annotated[str, Field(max_length=2000)]] | None = Field(
        None, max_length=10, description="The descriptions of an image (`image_caption`)"
    )
    objects: list[ObjectIn] | None = Field(
        None,
        max_length=500,
        description="The shapes of an image (`image_detection`, `image_segmentation`, `image_polyline`): a label and "
        "the points, as fractions of the image. A box is its 4 corners",
    )
    keypoints: list[KeypointIn] | None = Field(
        None, max_length=10000, description="The points of the instances of an image (`image_keypoints`)"
    )
    column: ColumnProposalIn | None = Field(
        None, description="What one column of the table is (`column_schema`: a row is a column, by its place)"
    )
    regions: list[RegionIn] | None = Field(
        None,
        max_length=20000,
        description="The stretches of a sound or a video, in seconds (`audio_segments`, `audio_transcription`, "
        "`video_segments`): a label for a segment, a text (and perhaps a label) for a transcription",
    )
    tracks: list[TrackIn] | None = Field(
        None,
        max_length=500,
        description="The objects followed through a video (`video_tracking`): each with its label and the keyframes of "
        "its box, in seconds and as fractions of the frame",
    )

    @classmethod
    def of(cls, payload: dict[str, Any]) -> "ProposalPayload":
        """A proposal as the server keeps it, in the shape of an answer."""
        pairs = payload.get("pairs")
        return cls(
            label_id=payload.get("label_id"),
            reason=payload.get("reason"),
            value=None if payload.get("value") is None else float(payload["value"]),
            spans=payload.get("spans"),
            pairs=None
            if pairs is None
            else [
                PairIn(
                    question=p["question"],
                    answer=p.get("answer") or "",
                    answer_span=Range(start=p["answer_span"][0], end=p["answer_span"][1])
                    if p.get("answer_span")
                    else None,
                    sources=[Range(start=a, end=b) for a, b in p.get("sources", [])],
                    reason=p.get("reason"),
                )
                for p in pairs
            ],
            cells=payload.get("cells"),
            labels=payload.get("labels"),
            captions=payload.get("captions"),
            objects=payload.get("objects"),
            keypoints=payload.get("keypoints"),
            column=payload.get("column"),
            regions=payload.get("regions"),
            tracks=payload.get("tracks"),
        )


class ProposalOut(BaseModel):
    """What a model proposed for a row. Not an answer: nothing counts until you validate it."""

    id: uuid.UUID
    run_id: uuid.UUID
    confidence: float | None
    payload: ProposalPayload

    @classmethod
    def of(cls, proposal: Proposal) -> "ProposalOut":
        return cls(
            id=proposal.id,
            run_id=proposal.run_id,
            confidence=proposal.confidence,
            payload=ProposalPayload.of(proposal.payload),
        )


class SpanOut(BaseModel):
    label_id: uuid.UUID
    start: int
    end: int
    text: str
    value: str | None
    reason: str | None


class SourceOut(BaseModel):
    start: int
    end: int
    text: str


class PairOut(BaseModel):
    question: str
    answer: str
    # Null when the answer was typed and is not a passage of the text.
    answer_span: Range | None
    sources: list[SourceOut]
    reason: str | None


class CellOut(BaseModel):
    column: str
    position: int
    issue_label_id: uuid.UUID
    original_value: str | None
    corrected_value: str | None
    reason: str | None


class CellWarningOut(BaseModel):
    """A corrected value that does not follow the formats of its column: kept as written, and told."""

    column: str
    value: str
    formats: list[str]
    code: Literal["format_mismatch"] = "format_mismatch"


class WarningOut(BaseModel):
    """A value that does not follow the formats of its label: kept as written, and told."""

    label_id: uuid.UUID
    start: int
    end: int
    value: str
    message: str


class AnswerOut(BaseModel):
    split: str
    row_index: int
    status: str
    source: str
    # `human`, or made from a proposal of a model: kept as it was (`model_accepted`) or corrected (`model_edited`).
    origin: Literal["human", "model_accepted", "model_edited"]
    proposal_id: uuid.UUID | None
    label_id: uuid.UUID | None
    reason: str | None
    # The version of the dataset the answer was given on.
    version_number: int
    updated_at: datetime
    # The number of a regression.
    value: float | None
    # A preference: the criteria named, and which output (`A` or `B`) was shown first to the person.
    criteria: list[str]
    shown_first: Literal["A", "B"] | None
    # What an extraction or a task of questions holds. Empty for a classification.
    spans: list[SpanOut]
    pairs: list[PairOut]
    warnings: list[WarningOut]
    # A review of cells: the cells flagged in the row, and the corrected values that break the formats of their column.
    cells: list[CellOut]
    cell_warnings: list[CellWarningOut]
    # An image: the labels (several allowed) and the descriptions.
    labels: list[uuid.UUID]
    captions: list[str]
    # An image: the shapes drawn on it and the points of its instances.
    objects: list[ObjectOut]
    keypoints: list[KeypointOut]
    # A sound, a video or a series: its stretches.
    regions: list[RegionOut]
    # A video: the objects followed through it.
    tracks: list[TrackOut]

    @classmethod
    def of(cls, view: AnswerView) -> "AnswerOut":
        a = view.annotation
        return cls(
            split=a.split,
            row_index=a.row_index,
            status=a.status,
            source=a.source,
            origin=a.origin,  # ty: ignore[invalid-argument-type]
            proposal_id=a.proposal_id,
            label_id=a.label_id,
            reason=a.reason,
            version_number=a.version_number,
            updated_at=a.updated_at,
            value=float(a.value) if a.value is not None else None,
            criteria=list(a.criteria or []),
            shown_first=a.shown_first,  # ty: ignore[invalid-argument-type]
            spans=[
                SpanOut(
                    label_id=s.label_id, start=s.start_char, end=s.end_char, text=s.text, value=s.value, reason=s.reason
                )
                for s in view.spans
            ],
            pairs=[
                PairOut(
                    question=p.pair.question,
                    answer=p.pair.answer,
                    answer_span=(
                        Range(start=p.pair.answer_start_char, end=p.pair.answer_end_char)
                        if p.pair.answer_start_char is not None and p.pair.answer_end_char is not None
                        else None
                    ),
                    sources=[SourceOut(start=s.start_char, end=s.end_char, text=s.text) for s in p.sources],
                    reason=p.pair.reason,
                )
                for p in view.pairs
            ],
            warnings=[
                WarningOut(label_id=w.label_id, start=w.start, end=w.end, value=w.value, message=w.message)
                for w in view.warnings
            ],
            cells=[
                CellOut(
                    column=c.column_name,
                    position=c.column_position,
                    issue_label_id=c.issue_label_id,
                    original_value=c.original_value,
                    corrected_value=c.corrected_value,
                    reason=c.reason,
                )
                for c in view.cells
            ],
            cell_warnings=[
                CellWarningOut(column=w.column, value=w.value, formats=w.formats) for w in view.cell_warnings
            ],
            labels=[c.label_id for c in view.choices],
            captions=[c.text for c in view.captions],
            objects=[
                ObjectOut(label_id=o.label_id, points=[(p[0], p[1]) for p in o.points], reason=o.reason)
                for o in view.objects
            ],
            keypoints=[
                KeypointOut(instance=k.instance, label_id=k.label_id, x=k.x, y=k.y, occluded=k.occluded)
                for k in view.keypoints
            ],
            regions=[
                RegionOut(
                    start=float(r.start), end=float(r.end), track=r.track, label_ids=ids, text=r.text, reason=r.reason
                )
                for r, ids in view.regions
            ],
            tracks=[
                TrackOut(
                    label_id=t.label_id,
                    keyframes=[
                        KeyframeOut(t=float(k.t), box=[k.x1, k.y1, k.x2, k.y2], outside=k.outside) for k in frames
                    ],
                    reason=t.reason,
                )
                for t, frames in view.tracks
            ],
        )

    @staticmethod
    def track_inputs(tracks: list[TrackIn] | None) -> list[TrackInput] | None:
        if tracks is None:
            return None
        return [
            TrackInput(
                t.label_id,
                [
                    KeyframeInput(Decimal(str(k.t)), (k.box[0], k.box[1], k.box[2], k.box[3]), k.outside)
                    for k in t.keyframes
                ],
                t.reason,
            )
            for t in tracks
        ]

    @staticmethod
    def region_inputs(regions: list[RegionIn] | None) -> list[RegionInput] | None:
        if regions is None:
            return None
        return [
            RegionInput(Decimal(str(r.start)), Decimal(str(r.end)), r.track, list(r.label_ids), r.text, r.reason)
            for r in regions
        ]

    @staticmethod
    def object_inputs(objects: list[ObjectIn] | None) -> list[ObjectInput] | None:
        return None if objects is None else [ObjectInput(o.label_id, list(o.points), o.reason) for o in objects]

    @staticmethod
    def keypoint_inputs(points: list[KeypointIn] | None) -> list[KeypointInput] | None:
        if points is None:
            return None
        return [KeypointInput(k.instance, k.label_id, k.x, k.y, k.occluded) for k in points]

    @staticmethod
    def span_inputs(spans: list[SpanIn] | None) -> list[SpanInput] | None:
        return None if spans is None else [SpanInput(s.label_id, s.start, s.end, s.value, s.reason) for s in spans]

    @staticmethod
    def cell_inputs(cells: list[CellIn] | None) -> list[CellInput] | None:
        if cells is None:
            return None
        return [CellInput(c.column, c.issue_label_id, c.corrected_value, c.reason) for c in cells]

    @staticmethod
    def pair_inputs(pairs: list[PairIn] | None) -> list[PairInput] | None:
        if pairs is None:
            return None
        return [
            PairInput(
                p.question,
                p.answer,
                (p.answer_span.start, p.answer_span.end) if p.answer_span else None,
                tuple((s.start, s.end) for s in p.sources),
                p.reason,
            )
            for p in pairs
        ]


class ImageOut(BaseModel):
    """The image of a row of a task on images."""

    path: str = Field(description="Its path in the dataset")
    url: str = Field(description="Where to fetch it: the API answers with a redirection to a signed address")
    width: int | None = Field(description="In pixels; none for a file that is not a readable PNG, JPEG or WebP")
    height: int | None


class MediaOut(BaseModel):
    """The sound or the video of a row of a task on sounds or videos."""

    path: str = Field(description="Its path in the dataset")
    url: str = Field(description="Where to play it: a redirection to a signed address that answers to ranges")
    peaks_url: str | None = Field(description="The peaks of a sound, to draw its waveform; none while not ready")
    proxy_url: str | None = Field(description="The light copy of a video, to play on; none while not ready")
    duration_s: float
    sample_rate: int | None
    channels: int | None
    fps: float | None
    width: int | None
    height: int | None


class SeriesOut(BaseModel):
    """The series of a row of a task on series."""

    id: uuid.UUID
    key: str
    points: int
    time_column: str | None
    start: datetime | None
    end: datetime | None
    freq: str | None = Field(description="The step between two points as an ISO 8601 duration, when it is constant")
    value_columns: list[Any]


class RowOut(BaseModel):
    row_index: int
    # The text to annotate. Empty for a table: it has its `values` instead.
    text: str
    # The cells of a row of a table, in the order of `RowsOut.columns`.
    values: list[Any]
    mine: AnswerOut | None
    # What a model proposed, when I have neither answered nor decided on it yet.
    proposal: ProposalOut | None
    # A task on images: the image of the row.
    image: ImageOut | None
    # A task on sounds or videos: the sound or the video of the row. A task on series: the series.
    media: MediaOut | None = None
    series: SeriesOut | None = None
    # A text to text task with a column of references: the reference of the row.
    reference: str | None = None
    # A preference: the two outputs, `A` then `B`, and the one the person who asks must see first (drawn for each
    # person and row, and the same each time).
    outputs: list[str] | None = None
    shown_first: Literal["A", "B"] | None = None


class RowsOut(BaseModel):
    split: str
    splits: list[str]
    total: int = Field(description="The rows that pass the filter")
    # The columns of a table (none for a text).
    columns: list[str]
    rows: list[RowOut]
    left: int | None = Field(
        None, description="A review by confidence: the proposals still to decide (no decision, no answer of mine)"
    )

    @classmethod
    def of(cls, page: RowsToAnnotate) -> "RowsOut":
        return cls(
            split=page.split,
            splits=page.splits,
            total=page.total,
            columns=page.columns,
            left=page.left,
            rows=[
                RowOut(
                    row_index=r.row_index,
                    text=r.text,
                    values=r.values,
                    mine=AnswerOut.of(r.mine) if r.mine else None,
                    proposal=ProposalOut.of(r.proposal) if r.proposal else None,
                    image=ImageOut(path=r.image.path, url=r.image.url, width=r.image.width, height=r.image.height)
                    if r.image
                    else None,
                    media=MediaOut(**vars(r.media)) if r.media else None,
                    series=SeriesOut(**vars(r.series)) if r.series else None,
                    reference=r.reference,
                    outputs=r.outputs,
                    shown_first=r.shown_first,  # ty: ignore[invalid-argument-type]
                )
                for r in page.rows
            ],
        )


class LabelCountOut(BaseModel):
    label_id: uuid.UUID
    answers: int


class TaskProgressOut(BaseModel):
    total: int = Field(description="Rows in the latest version of the dataset")
    mine_submitted: int = Field(description="Rows the person who asks answered and submitted")
    annotators: int


class TaskSummaryOut(TaskOut):
    """A task of the list of every task: the same as in the list of a dataset, and how far people got."""

    progress: TaskProgressOut

    @classmethod
    def of(cls, summary: TaskSummary) -> "TaskSummaryOut":
        p = summary.progress
        return cls(
            **TaskOut.from_view(summary.view).model_dump(),
            progress=TaskProgressOut(total=p.total, mine_submitted=p.submitted, annotators=p.annotators),
        )


class ProgressOut(BaseModel):
    total: int = Field(description="Rows in the latest version of the dataset")
    mine: int = Field(description="Answers of the person who asks")
    mine_submitted: int
    answered_rows: int = Field(description="Rows that have at least one answer, from anybody")
    annotators: int
    by_label: list[LabelCountOut]

    @classmethod
    def of(cls, p: Progress) -> "ProgressOut":
        return cls(
            total=p.total,
            mine=p.mine,
            mine_submitted=p.submitted,
            answered_rows=p.answered_rows,
            annotators=p.annotators,
            by_label=[LabelCountOut(label_id=k, answers=v) for k, v in p.by_label.items()],
        )
