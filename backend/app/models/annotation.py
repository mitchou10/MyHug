import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

OPEN, CLOSED = "open", "closed"
TASK_STATUSES = (OPEN, CLOSED)
# Every kind of task the interface knows (the same list as a model's tasks). The platform implements them one after the
# other: the service refuses the ones that are not there yet.
TASK_TYPES = (
    "classification",
    "ner",
    "qa",
    "regression",
    "row_label",
    "cell_review",
    "column_schema",
    "image_detection",
    "image_segmentation",
    "image_polyline",
    "image_keypoints",
    "image_classification",
    "image_caption",
    "image_vqa",
    "image_rating",
    "audio_classification",
    "audio_segments",
    "audio_transcription",
    "audio_caption",
    "audio_rating",
    "video_classification",
    "video_segments",
    "video_tracking",
    "video_caption",
    "video_rating",
    "timeseries_classification",
    "timeseries_segments",
    "timeseries_caption",
    "timeseries_rating",
    "text_to_text",
    "preference",
)
DRAFT, SUBMITTED = "draft", "submitted"
ANSWER_STATUSES = (DRAFT, SUBMITTED)
HUMAN, MODEL = "human", "model"
SOURCES = (HUMAN, MODEL)
# Extraction of entities: a label is a small unit (`entity`: a name, a date) or a meaning that is often longer
# (`semantic`: an offence, a sentence). `value_type` tells what the normalized value of an entity looks like.
ENTITY, SEMANTIC = "entity", "semantic"
LABEL_KINDS = (ENTITY, SEMANTIC)
VALUE_TYPES = ("text", "date", "number", "identifier", "amount")


class AnnotationTask(Base):
    """Something to annotate in a dataset: a kind of answer (`type`) for each row of its latest version.

    It points to a dataset and not to a version: it follows the latest one, and an answer keeps the version it was
    given on. What is particular to a kind of task (`text_column`, a scale...) is in `config`, checked by the service
    for each type, so that a new kind of task needs no new column."""

    __tablename__ = "annotation_tasks"
    __table_args__ = (
        CheckConstraint(f"type IN ({', '.join(repr(t) for t in TASK_TYPES)})", name="type"),
        CheckConstraint(f"status IN ({', '.join(repr(s) for s in TASK_STATUSES)})", name="status"),
        CheckConstraint("jsonb_typeof(config) = 'object'", name="config"),
        UniqueConstraint("dataset_id", "name", name="uq_annotation_tasks_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    type: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(10), default=OPEN, server_default=OPEN)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    created_by: Mapped[str] = mapped_column(String(255))
    created_by_username: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AnnotationLabel(Base):
    """A choice of a task. Deleting one is **logical**: it stays for the answers that use it, and the interface no
    longer offers it. Renaming or describing it changes the row, never its id: that is what makes a rename free."""

    __tablename__ = "annotation_labels"
    __table_args__ = (
        CheckConstraint(f"kind IN ({', '.join(repr(k) for k in LABEL_KINDS)})", name="kind"),
        CheckConstraint(f"value_type IN ({', '.join(repr(v) for v in VALUE_TYPES)})", name="value_type"),
        # The name of a label is free again once the label is deleted.
        Index(
            "uq_annotation_labels_name",
            "task_id",
            text("lower(name)"),
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_tasks.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    # The order of the interface, and the keys 1, 2, 3...
    position: Mapped[int] = mapped_column(Integer, default=0)
    # Entity extraction only (a classification keeps the defaults): what the label marks, the shape of the normalized
    # value of an entity (`formats`, several are allowed) and examples shown to the annotators.
    kind: Mapped[str] = mapped_column(String(10), default=ENTITY, server_default=ENTITY)
    value_type: Mapped[str] = mapped_column(String(10), default="text", server_default="text")
    formats: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    examples: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Annotation(Base):
    """The answer of one annotator to one row of a task: at most one of each. It points to the **exact version** of the
    dataset and to a hash of the text it was given on, so that an answer to a text that changed since can be told."""

    __tablename__ = "annotations"
    __table_args__ = (
        CheckConstraint(f"status IN ({', '.join(repr(s) for s in ANSWER_STATUSES)})", name="status"),
        CheckConstraint(f"source IN ({', '.join(repr(s) for s in SOURCES)})", name="source"),
        CheckConstraint("origin IN ('human', 'model_accepted', 'model_edited')", name="origin"),
        CheckConstraint("row_index >= 0", name="row_index"),
        UniqueConstraint("task_id", "split", "row_index", "annotator", name="uq_annotations_row"),
        Index("ix_annotations_task_id_annotator", "task_id", "annotator"),
        Index("ix_annotations_task_id_split_row_index", "task_id", "split", "row_index"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_tasks.id", ondelete="CASCADE"))
    split: Mapped[str] = mapped_column(String(50))
    row_index: Mapped[int] = mapped_column(Integer)
    # The version of the dataset the answer was given on (its number), and the fingerprint of the text it saw.
    version_number: Mapped[int] = mapped_column(Integer)
    text_sha256: Mapped[str] = mapped_column(String(64))
    annotator: Mapped[str] = mapped_column(String(255))
    annotator_username: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10), default=SUBMITTED, server_default=SUBMITTED)
    # Who made the answer: a person (`human`), or it came from a proposal of a model (later).
    source: Mapped[str] = mapped_column(String(10), default=HUMAN, server_default=HUMAN)
    # Classification: the label chosen, and why (free, optional).
    label_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("annotation_labels.id"))
    reason: Mapped[str | None] = mapped_column(Text)
    # A preference: the criteria that made the choice (names from the task), and which of the two outputs, `A` or `B`,
    # the person saw first (the order is drawn for each person and kept with the answer).
    criteria: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    shown_first: Mapped[str | None] = mapped_column(String(1))
    # Regression: the number given, as a decimal so that a step of 0.05 keeps no rounding error.
    value: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    # A table with a key column: the key of the row, to find it again when a version changes the order of the rows.
    row_key: Mapped[str | None] = mapped_column(Text)
    # Made from a proposal of a model: which one and which run, and whether it was kept as it was or corrected.
    origin: Mapped[str] = mapped_column(String(20), default="human", server_default="human")
    proposal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("proposals.id", ondelete="SET NULL"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("preannotation_runs.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AnnotationSpan(Base):
    """A passage of the text an annotator marked with a label (entity extraction). The offsets are in **characters** of
    the text of the row, the end excluded, so they do not depend on how a screen cuts the text into words.

    Spans may overlap and a passage may carry several labels: only the exact same passage with the same label twice is
    refused. `text` is a copy of the passage, made by the server from the text of the row, so that an answer can be read
    without the dataset."""

    __tablename__ = "annotation_spans"
    __table_args__ = (
        CheckConstraint("start_char >= 0 AND end_char > start_char", name="offsets"),
        UniqueConstraint("annotation_id", "start_char", "end_char", "label_id", name="uq_annotation_spans_passage"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    label_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_labels.id"))
    start_char: Mapped[int] = mapped_column(Integer)
    end_char: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    # The value as the annotator wrote it, checked against the formats of the label (a warning, never an error).
    value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)


class QaPair(Base):
    """A question and its answer, for one row. An annotation holds several. The answer is either a passage of the text
    (`answer_start_char`..`answer_end_char`, in characters, end excluded) or typed by hand (then both are null)."""

    __tablename__ = "qa_pairs"
    __table_args__ = (
        CheckConstraint(
            "(answer_start_char IS NULL AND answer_end_char IS NULL) OR "
            "(answer_start_char >= 0 AND answer_end_char > answer_start_char)",
            name="answer_offsets",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    answer_start_char: Mapped[int | None] = mapped_column(Integer)
    answer_end_char: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)


class QaSource(Base):
    """A passage of the text that supports the answer of a pair. A pair may have several, and the sources of two pairs
    may overlap. `text` is copied from the row by the server."""

    __tablename__ = "qa_sources"
    __table_args__ = (CheckConstraint("start_char >= 0 AND end_char > start_char", name="offsets"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    pair_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("qa_pairs.id", ondelete="CASCADE"), index=True)
    start_char: Mapped[int] = mapped_column(Integer)
    end_char: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class AnnotationCell(Base):
    """A cell of a row that someone flagged (review of the cells of a table): what is wrong with it (`issue_label_id`),
    what it should be (`corrected_value`, text: the right value may not be a number) and why. A row has one per column
    at most, and a cell with no problem has none. `original_value` is a copy made by the server from the row, so that
    the answer can be read without the dataset."""

    __tablename__ = "annotation_cells"
    __table_args__ = (
        UniqueConstraint("annotation_id", "column_name", name="uq_annotation_cells_column"),
        Index("ix_annotation_cells_column_name_issue_label_id", "column_name", "issue_label_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    # The column is found by its name, never by its place; its place is kept for information.
    column_name: Mapped[str] = mapped_column(String(255))
    column_position: Mapped[int] = mapped_column(Integer)
    issue_label_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_labels.id"))
    original_value: Mapped[str | None] = mapped_column(Text)
    corrected_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)


class ColumnAnnotation(Base):
    """What one annotator says a column is: its role (a label of the task), the type of its values, its formats, its
    unit and what it means. It belongs to no row, so it is not in `annotations`. It only proposes: the schema of the
    dataset changes when someone who can edit it applies a proposal."""

    __tablename__ = "column_annotations"
    __table_args__ = (
        CheckConstraint(f"value_type IN ({', '.join(repr(v) for v in VALUE_TYPES)})", name="value_type"),
        UniqueConstraint("task_id", "annotator", "column_name", name="uq_column_annotations_column"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_tasks.id", ondelete="CASCADE"), index=True)
    annotator: Mapped[str] = mapped_column(String(255))
    annotator_username: Mapped[str] = mapped_column(String(255))
    column_name: Mapped[str] = mapped_column(String(255))
    role_label_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("annotation_labels.id"))
    value_type: Mapped[str] = mapped_column(String(10), default="text", server_default="text")
    formats: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    unit: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AnnotationChoice(Base):
    """A label chosen for an image that may have several (multi-label classification). A single label stays in
    `annotations.label_id`, as for a text: only a task that allows several uses this table."""

    __tablename__ = "annotation_choices"
    __table_args__ = (UniqueConstraint("annotation_id", "label_id", name="uq_annotation_choices_label"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    label_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_labels.id"))
    position: Mapped[int] = mapped_column(Integer, default=0)


class AnnotationCaption(Base):
    """A description of an image, a sound, a video or a series, in the annotator's own words. An answer holds one or
    several, in order."""

    __tablename__ = "annotation_captions"
    __table_args__ = (UniqueConstraint("annotation_id", "position", name="uq_annotation_captions_position"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class AnnotationRegion(Base):
    """A stretch of a sound, a video or a series that an answer marks: from `start` to `end` (seconds from the start of
    a file, or the place of a point in a series), on one of the tracks of the task, with a label, a text or both.
    Regions may overlap, even on one track."""

    __tablename__ = "annotation_regions"
    __table_args__ = (
        UniqueConstraint("annotation_id", "position", name="uq_annotation_regions_position"),
        CheckConstraint('"end" > start AND start >= 0 AND track >= 0', name="bounds"),
        Index("ix_annotation_regions_start", "annotation_id", "start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    start: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    end: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    track: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    text: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)


class AnnotationRegionLabel(Base):
    """The label of a region (a segment has one, the speaker of a transcription is one)."""

    __tablename__ = "annotation_region_labels"

    region_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("annotation_regions.id", ondelete="CASCADE"), primary_key=True
    )
    label_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_labels.id"), primary_key=True)


class AnnotationTrack(Base):
    """An object followed through a video: one of the tracks of an answer to a task of tracking, with its label. Its
    keyframes say where its box is; the box between two of them is worked out (`app.services.tracking.box_at`)."""

    __tablename__ = "annotation_tracks"
    __table_args__ = (UniqueConstraint("annotation_id", "position", name="uq_annotation_tracks_position"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    label_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_labels.id"))
    reason: Mapped[str | None] = mapped_column(Text)


class TrackKeyframe(Base):
    """Where the box of a track is at a time of the video (seconds): its corners are fractions of the frame, between 0
    and 1. `outside` says that the object left the frame at that time: it is hidden from there until the next keyframe
    that is not outside. A track has one keyframe at a time at most."""

    __tablename__ = "track_keyframes"
    __table_args__ = (
        UniqueConstraint("track_id", "t", name="uq_track_keyframes_time"),
        CheckConstraint("t >= 0 AND x1 >= 0 AND x2 <= 1 AND x1 < x2 AND y1 >= 0 AND y2 <= 1 AND y1 < y2", name="box"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    track_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_tracks.id", ondelete="CASCADE"), index=True)
    t: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)
    outside: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class ImageObject(Base):
    """A shape drawn on an image: a polygon (detection, segmentation) or an open line, with its label. The points are
    fractions of the image, between 0 and 1, so that the answer holds if the image is shown at another size. The shape
    is read and written as a whole: no table for the points."""

    __tablename__ = "image_objects"
    __table_args__ = (
        UniqueConstraint("annotation_id", "position", name="uq_image_objects_position"),
        CheckConstraint("kind in ('polygon', 'polyline')", name="kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    label_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_labels.id"))
    kind: Mapped[str] = mapped_column(String(16))
    points: Mapped[list[list[float]]] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class ImageKeypoint(Base):
    """A named point of an instance (one person, one sign...) on an image, and whether it is hidden behind something."""

    __tablename__ = "image_keypoints"
    __table_args__ = (UniqueConstraint("annotation_id", "instance", "label_id", name="uq_image_keypoints_point"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    annotation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotations.id", ondelete="CASCADE"), index=True)
    instance: Mapped[int] = mapped_column(Integer)
    label_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_labels.id"))
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    occluded: Mapped[bool] = mapped_column(Boolean, default=False)
