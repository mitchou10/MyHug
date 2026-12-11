import hashlib
import json
import math
import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.models import (
    Annotation,
    AnnotationCaption,
    AnnotationCell,
    AnnotationChoice,
    AnnotationLabel,
    AnnotationRegion,
    AnnotationSpan,
    AnnotationTask,
    AnnotationTrack,
    Dataset,
    DatasetColumn,
    ImageKeypoint,
    ImageObject,
    Proposal,
    ProposalDecision,
    QaPair,
    QaSource,
    TrackKeyframe,
)
from app.models.annotation import CLOSED, DRAFT, ENTITY, HUMAN, LABEL_KINDS, OPEN, SUBMITTED, TASK_TYPES, VALUE_TYPES
from app.models.dataset_member import ANNOTATOR
from app.repositories.annotations import AnnotationRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.repositories.datasets import DatasetRepository
from app.repositories.preannotations import PreannotationRepository
from app.services import proposal_diff
from app.services.actor import Actor
from app.services.dataset_access import EDITORS, DatasetAccess
from app.services.dataset_versions import DatasetVersionService, splits_of
from app.services.errors import (
    InvalidTask,
    LabelNotFound,
    NotAllowed,
    ProposalDecided,
    ProposalNotFound,
    RowNotFound,
    TaskClosed,
    TaskNameTaken,
    TaskNotFound,
)
from app.services.image_files import ImageFiles, ImageRef, SignedImage
from app.services.timed_files import Element, MediaRef, SeriesRef, SignedMedia, SignedSeries, TimedFiles
from app.services.value_formats import matches

# The kinds of task that can be made today: the others are known (the list of the interface) but come later.
IMPLEMENTED = (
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
    "video_tracking",
    "timeseries_classification",
    "timeseries_caption",
    "timeseries_rating",
    "audio_segments",
    "audio_transcription",
    "video_segments",
    "timeseries_segments",
    "text_to_text",
    "preference",
)
# The tasks on an image: the rows are the image files of the dataset.
GEOMETRIC = ("image_detection", "image_segmentation", "image_polyline")
# A number on the scale of the task, for a whole image, sound, video or series.
RATING = ("image_rating", "audio_rating", "video_rating", "timeseries_rating")
IMAGES = ("image_classification", "image_caption", "image_vqa", "image_rating", *GEOMETRIC, "image_keypoints")
# The tasks that mark stretches of a sound, a video or a series, on the tracks of the task.
REGIONAL = ("audio_segments", "audio_transcription", "video_segments", "timeseries_segments")
MAX_TRACKS = 16
MAX_REGIONS = 20_000
MAX_REGION_TEXT = 5000
# The shortest region: a twentieth of a second for a sound or a video, one point for a series.
MIN_REGION = Decimal("0.05")
# The tasks on a sound, a video or a series: one answer for the whole element. The rows are the sounds, the videos or
# the series of the dataset.
TIMED = (
    "audio_classification",
    "audio_caption",
    "video_classification",
    "video_caption",
    "timeseries_classification",
    "timeseries_caption",
    "audio_rating",
    "video_rating",
    "timeseries_rating",
    *REGIONAL,
    "video_tracking",
)
# The task that follows objects through a video: one track for each object, a box at each of its keyframes.
TRACKING = ("video_tracking",)
MAX_OBJECT_TRACKS = 500
MAX_KEYFRAMES = 5000  # on a track
MAX_ALL_KEYFRAMES = 50_000  # in an answer
# What the answers of an element hold: a label (or several), or captions.
CHOOSING = ("image_classification", "audio_classification", "video_classification", "timeseries_classification")
CAPTIONING = ("image_caption", "audio_caption", "video_caption", "timeseries_caption")
# The tasks whose rows are not rows of a table: images, sounds, videos, series.
ELEMENTS = (*IMAGES, *TIMED)
# The tasks answered with a number on a scale of the task: a regression on a table, a rating of an element.
SCALED = ("regression", *RATING)
MAX_CAPTIONS = 10
MAX_CAPTION = 2000
# Shapes: how many on an image, and how many points in one (a task may choose a lower or a higher limit).
MAX_OBJECTS = 500
MAX_POINTS = 500
MAX_POINTS_LIMIT = 5000
MAX_INSTANCES = 100
# A task that describes the columns has one "row" for each column, in a split of its own: the position of the column.
COLUMN_SPLIT = "columns"
COLUMN_SAMPLE_ROWS = 200  # the rows read to show some values of each column
COLUMN_SAMPLE_VALUES = 20  # the values of a column given to a preannotator
COLUMN_SAMPLE_CHARS = 200
# How a review by confidence is ordered: the least sure first, or the most sure first.
REVIEW_ORDERS = ("confidence_asc", "confidence_desc")
# The tasks on a table: they read the whole row, not one column of text.
TABULAR = ("row_label", "regression", "cell_review")

# The task that describes the columns of a table: it has no rows to answer.
COLUMNAR = ("column_schema",)
TEXTUAL = ("classification", "ner", "qa", "text_to_text")
# A text to text task: the person writes the text a row should give, up to MAX_TEXTS of them (stored as the captions
# of the answer: texts in a list).
TEXT_TO_TEXT = "text_to_text"
MAX_TEXTS = 5
MAX_WRITTEN = 20_000
MAX_INSTRUCTION = 1000
# A preference: a prompt, two outputs, and which one is better. The answer is one of three labels the task is made with
# (`A`, `B`, `tie`), so that agreement, counts and proposals are those of a classification.
PREFERENCE = "preference"
PREFERENCE_LABELS = ("A", "B", "tie")
MAX_CRITERIA = 12
# Who may answer: the people who may edit, and the members given the role of annotator.
ANNOTATORS = (*EDITORS, ANNOTATOR)


def modality_of(task_type: str) -> str:
    """The kind of data a task reads, as the statistics of the models tell it."""
    if task_type in IMAGES:
        return "image"
    if task_type in (*TABULAR, *COLUMNAR):
        return "table"
    for kind in ("audio", "video", "timeseries"):
        if task_type.startswith(kind):
            return kind
    return "text"


MAX_LABELS = 200
MAX_ROWS_PAGE = 100
MAX_TABLE_PAGE = 200
# Sorting reads a whole split: not beyond this many rows.
MAX_SORT_ROWS = 20_000
MAX_CELL = 5000  # the longest corrected value
FILTERS = ("all", "todo", "done", "flagged")
MAX_SPANS = 500
MAX_PAIRS = 50
MAX_SOURCES = 20
MAX_FORMATS = 20
MAX_EXAMPLES = 20
MAX_TEXT = 500  # the longest format or example


@dataclass(frozen=True)
class LabelInput:
    """A label as it is sent. Kind, type, formats and examples are those of an extraction of entities."""

    name: str
    description: str = ""
    kind: str = ENTITY
    value_type: str = "text"
    formats: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()


@dataclass(frozen=True)
class ScaleInput:
    """The scale of a regression: the numbers an annotator may give, from `min` to `max`."""

    min: float
    max: float
    step: float = 1
    unit: str | None = None
    min_label: str | None = None
    max_label: str | None = None


@dataclass(frozen=True)
class SpanInput:
    label_id: uuid.UUID
    start: int
    end: int
    value: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class PairInput:
    question: str
    answer: str = ""
    # Set when the answer is a passage of the text: the server then takes the answer from the text itself.
    answer_span: tuple[int, int] | None = None
    sources: tuple[tuple[int, int], ...] = ()
    reason: str | None = None


@dataclass(frozen=True)
class RegionInput:
    """A stretch of an element: seconds from the start of a sound or a video, or the place of the points of a series."""

    start: Decimal
    end: Decimal
    track: int = 0
    label_ids: list[uuid.UUID] = field(default_factory=list)
    text: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class KeyframeInput:
    """Where the box of a track is at a time of the video (seconds): the corners are fractions of the frame."""

    t: Decimal
    box: tuple[float, float, float, float]
    outside: bool = False


@dataclass(frozen=True)
class TrackInput:
    """An object followed through a video: its label and its keyframes."""

    label_id: uuid.UUID
    keyframes: list[KeyframeInput] = field(default_factory=list)
    reason: str | None = None


@dataclass(frozen=True)
class ObjectInput:
    """A shape on an image: its label and its points, as fractions of the image (0 to 1)."""

    label_id: uuid.UUID
    points: list[tuple[float, float]]
    reason: str | None = None


@dataclass(frozen=True)
class KeypointInput:
    """A named point of an instance (one person, one sign...), and whether it is hidden behind something."""

    instance: int
    label_id: uuid.UUID
    x: float
    y: float
    occluded: bool = False


@dataclass(frozen=True)
class ColumnInput:
    """What a model says a column of the table is (a proposal for a task that describes the columns)."""

    name: str
    role_label_id: uuid.UUID | None = None
    value_type: str = "text"
    formats: tuple[str, ...] = ()
    unit: str | None = None
    description: str = ""


@dataclass(frozen=True)
class ColumnSample:
    """A column of the table and a few of its values: what a preannotator reads to describe it."""

    name: str
    dtype: str
    value_type: str
    description: str
    values: list[str]


@dataclass(frozen=True)
class CellInput:
    """A cell of a row that is flagged: which column, what is wrong, and what it should be."""

    column: str
    issue_label_id: uuid.UUID
    corrected_value: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class AnswerBody:
    """What an answer holds, by kind of task: a label (classification), passages (extraction), pairs (questions)."""

    label_id: uuid.UUID | None = None
    reason: str | None = None
    spans: list[SpanInput] | None = None
    pairs: list[PairInput] | None = None
    # Regression: the number given.
    value: Decimal | None = None
    # Review of the cells of a table: the cells flagged in the row.
    cells: list[CellInput] | None = None
    # An image that may have several labels (multi-label classification), and its descriptions.
    labels: list[uuid.UUID] | None = None
    captions: list[str] | None = None
    # Shapes drawn on an image (detection, segmentation, lines), and the points of its instances (keypoints).
    objects: list[ObjectInput] | None = None
    keypoints: list[KeypointInput] | None = None
    # Stretches of a sound, a video or a series (segments, transcription).
    regions: list[RegionInput] | None = None
    # Objects followed through a video (tracking).
    tracks: list[TrackInput] | None = None
    # A task that describes the columns: what a model says one column is.
    column: ColumnInput | None = None
    # A preference: the criteria of the task that made the choice.
    criteria: list[str] | None = None


@dataclass(frozen=True)
class PairView:
    pair: QaPair
    sources: list[QaSource]


@dataclass(frozen=True)
class ValueWarning:
    """A value that does not follow the formats of its label. Only a warning: the value is kept as it was written."""

    label_id: uuid.UUID
    start: int
    end: int
    value: str
    message: str


@dataclass(frozen=True)
class CellWarning:
    """A corrected value that does not follow the formats of its column: kept as written, and told."""

    column: str
    value: str
    formats: list[str]


@dataclass(frozen=True)
class AnswerView:
    annotation: Annotation
    spans: list[AnnotationSpan]
    pairs: list[PairView]
    warnings: list[ValueWarning]
    cells: list[AnnotationCell] = field(default_factory=list)
    cell_warnings: list[CellWarning] = field(default_factory=list)
    choices: list[AnnotationChoice] = field(default_factory=list)
    captions: list[AnnotationCaption] = field(default_factory=list)
    objects: list[ImageObject] = field(default_factory=list)
    keypoints: list[ImageKeypoint] = field(default_factory=list)
    regions: list[tuple[AnnotationRegion, list[uuid.UUID]]] = field(default_factory=list)
    tracks: list[tuple[AnnotationTrack, list[TrackKeyframe]]] = field(default_factory=list)


@dataclass(frozen=True)
class TaskView:
    task: AnnotationTask
    dataset: Dataset
    labels: list[AnnotationLabel]
    # What the person who asks may do.
    can_edit: bool
    can_annotate: bool


def status_of(task_status: str, total: int, submitted: int) -> str:
    """Where a person stands on a task: closed, nothing submitted (todo), every row submitted (done), or in between."""
    if task_status == CLOSED:
        return "closed"
    if submitted <= 0:
        return "todo"
    return "done" if total > 0 and submitted >= total else "doing"


@dataclass(frozen=True)
class TaskSummary:
    """A task in the list of every task: what the dataset's list gives, with how far the person and the others got."""

    view: TaskView
    progress: "Progress"
    status: str


@dataclass(frozen=True)
class RowToAnnotate:
    split: str
    row_index: int
    text: str
    # The answer of the person who asks, if there is one.
    mine: AnswerView | None
    values: list[Any] = field(default_factory=list)
    # What a model proposed for the row, when the person has neither answered nor decided on it: never an answer.
    proposal: Proposal | None = None
    # An image task: the image of the row, where to fetch it and its size.
    image: ImageRef | None = None
    # A sound or a video, or a series: what to play or draw.
    media: MediaRef | None = None
    series: SeriesRef | None = None
    # A text to text task: the reference text of the row, when the task has a column of references.
    reference: str | None = None
    # A preference: the two outputs, `A` then `B`, and the one the person who asks sees first (`text` is the prompt).
    outputs: list[str] | None = None
    shown_first: str | None = None


@dataclass(frozen=True)
class RowsToAnnotate:
    split: str
    splits: list[str]
    total: int
    rows: list[RowToAnnotate]
    # A table: the names of its columns (nothing for a text), and the cells of each row in `RowToAnnotate.values`.
    columns: list[str] = field(default_factory=list)
    # In a review by confidence: how many of the proposals shown are still to decide (no answer, no decision of mine).
    left: int | None = None


@dataclass(frozen=True)
class Progress:
    total: int
    # What the person who asks answered, and how many rows have at least one answer, from anybody.
    mine: int
    submitted: int
    answered_rows: int
    annotators: int
    by_label: dict[uuid.UUID, int]


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _clean(name: str, what: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise InvalidTask(f"The {what} needs a name")
    return name


def _tracks(names: list[str]) -> list[str]:
    """The tracks of a task of regions: one to sixteen names, each different."""
    cleaned = [_clean(n, "track") for n in names]
    if not 1 <= len(cleaned) <= MAX_TRACKS:
        raise InvalidTask(f"A task has between 1 and {MAX_TRACKS} tracks")
    if len({n.lower() for n in cleaned}) != len(cleaned):
        raise InvalidTask("Two tracks have the same name")
    return cleaned


def _instruction(given: str | None) -> str:
    """What is asked of a text to text task, in a few lines shown above each row."""
    text = (given or "").strip()
    if len(text) > MAX_INSTRUCTION:
        raise InvalidTask(f"An instruction has at most {MAX_INSTRUCTION} characters")
    return text


def preference_text(prompt: str, first: str, second: str) -> str:
    """What the answer to a preference is fingerprinted on: the prompt and the two outputs, so that an answer given to
    outputs that changed since can be told."""
    return json.dumps([prompt, first, second], ensure_ascii=False)


def _criteria(given: list[str]) -> list[str]:
    """What a person may say made the choice of a preference: a few short, different names."""
    names = [" ".join(c.split()) for c in given]
    if any(not n or len(n) > 100 for n in names):
        raise InvalidTask("A criterion is a name of at most 100 characters")
    if len({n.lower() for n in names}) != len(names):
        raise InvalidTask("Two criteria have the same name")
    if len(names) > MAX_CRITERIA:
        raise InvalidTask(f"A preference has at most {MAX_CRITERIA} criteria")
    return names


def shown_first_of(task_id: uuid.UUID, split: str, row_index: int, user_id: str) -> str:
    """Which output of a preference a person sees first: drawn from the task, the row and the person, so that it is
    fair between the two (the position does not favour one source) and is the same each time the row is shown."""
    digest = hashlib.sha256(f"{task_id}:{split}:{row_index}:{user_id}".encode()).digest()
    return "A" if digest[0] % 2 == 0 else "B"


def _list_of_text(values: Any, what: str, most: int) -> list[str]:
    cleaned = [" ".join(str(v).split()) for v in values or []]
    cleaned = [v for v in dict.fromkeys(cleaned) if v]
    if len(cleaned) > most or any(len(v) > MAX_TEXT for v in cleaned):
        raise InvalidTask(f"A label has at most {most} {what}, of {MAX_TEXT} characters at most")
    return cleaned


def _label_extras(kind: str, value_type: str, formats: Any, examples: Any) -> dict[str, Any]:
    """What is particular to the label of an extraction of entities, checked."""
    if kind not in LABEL_KINDS:
        raise InvalidTask(f"A label is one of: {', '.join(LABEL_KINDS)}")
    if value_type not in VALUE_TYPES:
        raise InvalidTask(f"The type of a value is one of: {', '.join(VALUE_TYPES)}")
    return {
        "kind": kind,
        "value_type": value_type,
        "formats": _list_of_text(formats, "formats", MAX_FORMATS),
        "examples": _list_of_text(examples, "examples", MAX_EXAMPLES),
    }


def _plain(label: LabelInput) -> bool:
    return (label.kind, label.value_type, label.formats, label.examples) == (ENTITY, "text", (), ())


def _missing(value: Any, nulls: set[str]) -> bool:
    return value is None or str(value) in nulls


def _sort_key(value: Any) -> tuple[int, float, str]:
    """Numbers before text, each in its own order."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return (0, float(value), "")
    return (1, 0.0, str(value).lower())


def _scale_config(scale: ScaleInput) -> dict[str, Any]:
    """The scale of a regression as the task keeps it. What is outside of it is refused when answering."""
    numbers = (scale.min, scale.max, scale.step)
    if not all(isinstance(n, int | float) and math.isfinite(n) for n in numbers):
        raise InvalidTask("The scale is made of finite numbers")
    if scale.min >= scale.max:
        raise InvalidTask("The minimum of the scale is below its maximum")
    if scale.step <= 0:
        raise InvalidTask("The step of the scale is above zero")
    return {
        "min": scale.min,
        "max": scale.max,
        "step": scale.step,
        "unit": _short(scale.unit),
        "min_label": _short(scale.min_label),
        "max_label": _short(scale.max_label),
    }


def _short(value: str | None) -> str | None:
    cleaned = " ".join((value or "").split())
    if len(cleaned) > 100:
        raise InvalidTask("A unit or a name of an end of the scale has at most 100 characters")
    return cleaned or None


class AnnotationService:
    """The tasks of annotation of a dataset, their labels and the answers of the annotators.

    A task is made by the people who can edit the dataset; it is read by everybody who can read the dataset; it is
    answered by the people who can edit it and by its annotators. An answer is always the answer of one person to one
    row: the platform keeps what was said, never what someone else would conclude from it."""

    def __init__(
        self,
        access: DatasetAccess,
        datasets: DatasetRepository,
        annotations: AnnotationRepository,
        versions: DatasetVersionRepository,
        reading: DatasetVersionService,
        proposals: PreannotationRepository,
        images: ImageFiles,
        timed: TimedFiles,
        *,
        max_tasks: int,
    ) -> None:
        self._access = access
        self._datasets = datasets
        self._annotations = annotations
        self._versions = versions
        self._reading = reading
        self._proposals = proposals
        self._images = images
        self._timed = timed
        self._max_tasks = max_tasks

    # ---- finding things

    async def _load(self, actor: Actor, task_id: uuid.UUID) -> tuple[AnnotationTask, Dataset, str | None]:
        task = await self._annotations.task(task_id)
        dataset = await self._datasets.get(task.dataset_id) if task else None
        if task is None or dataset is None:
            raise TaskNotFound
        role = await self._access.role(actor, dataset)
        if dataset.visibility != "public" and role is None:
            raise TaskNotFound  # a private dataset looks like it does not exist
        return task, dataset, role

    async def load(self, actor: Actor, task_id: uuid.UUID) -> tuple[AnnotationTask, Dataset, str | None]:
        """A task the actor can see, its dataset and what the actor is for it (for the services next to this one)."""
        return await self._load(actor, task_id)

    async def _view(self, task: AnnotationTask, dataset: Dataset, role: str | None) -> TaskView:
        return TaskView(
            task,
            dataset,
            await self._annotations.labels(task.id),
            can_edit=role in EDITORS,
            can_annotate=role in ANNOTATORS,
        )

    async def _editable(self, actor: Actor, task_id: uuid.UUID) -> tuple[AnnotationTask, Dataset]:
        task, dataset, role = await self._load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        return task, dataset

    # ---- tasks

    async def list_tasks(
        self,
        actor: Actor,
        *,
        query: str | None,
        task_type: str | None,
        dataset: tuple[str, str] | None,
        created_by_me: bool,
        status: str | None,
        sort: str,
        limit: int,
        offset: int,
    ) -> tuple[list[TaskSummary], int]:
        """The tasks of every dataset the person may see, with how far they got on each: a page, and how many there are.

        `status` is `todo` (open, nothing of mine submitted), `doing`, `done` (every row submitted) or `closed`. `todo`
        and `closed` are told by the database; `doing` and `done` need the rows of each task I answered, so only those
        are measured (never the others). `sort` is `updated`, or `progress` (the fewest rows I submitted first)."""
        measured = status in ("doing", "done")
        found, total = await self._annotations.page_tasks(
            user_id=actor.user_id,
            is_admin=actor.is_admin,
            columnar=COLUMNAR,
            query=query,
            task_type=task_type,
            dataset=dataset,
            created_by_me=created_by_me,
            status="started" if measured else status,
            sort=sort,
            limit=None if measured else limit,
            offset=0 if measured else offset,
        )
        summaries = [await self._summary(actor, task, owned) for task, owned in found]
        if measured:
            summaries = [s for s in summaries if s.status == status]
            total = len(summaries)
            summaries = summaries[offset : offset + limit]
        return summaries, total

    async def _summary(self, actor: Actor, task: AnnotationTask, dataset: Dataset) -> TaskSummary:
        view = await self._view(task, dataset, await self._access.role(actor, dataset))
        progress = await self._progress(actor, task, dataset)
        return TaskSummary(view, progress, status_of(task.status, progress.total, progress.submitted))

    async def tasks(self, actor: Actor, owner: str, name: str) -> list[TaskView]:
        dataset, role = await self._access.get_readable(actor, owner, name)
        return [await self._view(task, dataset, role) for task in await self._annotations.tasks_of(dataset.id)]

    async def get(self, actor: Actor, task_id: uuid.UUID) -> TaskView:
        task, dataset, role = await self._load(actor, task_id)
        return await self._view(task, dataset, role)

    async def _text_columns(self, dataset: Dataset) -> list[str]:
        """The columns of the latest version, the same in every split of a dataset that is well made."""
        version = await self._versions.latest(dataset.id)
        if version is None:
            raise InvalidTask("This dataset has no rows yet")
        files = await self._versions.files(version.id)
        splits = splits_of(files)
        if not splits:
            raise InvalidTask("This dataset has no rows yet: its files may still be read")
        first = next(f for f in files if f.split == splits[0].name)
        return [c["name"] for c in first.columns]

    async def create(
        self,
        actor: Actor,
        owner: str,
        name: str,
        *,
        task_name: str,
        type: str,
        text_column: str | None,
        labels: list[LabelInput],
        scale: ScaleInput | None = None,
        multiple: bool = False,
        max_points: int | None = None,
        tracks: list[str] | None = None,
        reference_column: str | None = None,
        instruction: str | None = None,
        max_answers: int | None = None,
        prompt_column: str | None = None,
        output_columns: list[str] | None = None,
        criteria: list[str] | None = None,
    ) -> TaskView:
        dataset = await self._access.get_editable(actor, owner, name)
        if type not in TASK_TYPES or type not in IMPLEMENTED:
            raise InvalidTask(f"Tasks of type {type!r} cannot be made yet")
        task_name = _clean(task_name, "task")
        if await self._annotations.name_taken(dataset.id, task_name):
            raise TaskNameTaken
        if len(await self._annotations.tasks_of(dataset.id)) >= self._max_tasks:
            raise InvalidTask(f"A dataset has at most {self._max_tasks} tasks")
        if type in IMAGES:
            if dataset.modality != "image":
                raise InvalidTask("A task on images needs a dataset of images")
            if text_column is not None:
                raise InvalidTask("A task on images reads the images: it has no text column")
            _, found = await self._images.latest(dataset)
            if not found:
                raise InvalidTask("This dataset has no images yet: its files may still be read")
        elif type in TIMED:
            kind = type.split("_")[0]
            if dataset.modality != kind:
                raise InvalidTask(f"A task on {kind} needs a dataset of {kind}")
            if text_column is not None:
                raise InvalidTask(f"A task on {kind} reads the whole element: it has no text column")
            _, found = await self._timed.latest(dataset, kind)
            if not found:
                raise InvalidTask(f"This dataset has no {kind} yet: its files may still be read")
        else:
            if dataset.modality in ("image", "audio", "video", "timeseries"):
                raise InvalidTask(f"A dataset of {dataset.modality} is annotated with tasks on {dataset.modality}")
            columns = await self._text_columns(dataset)
            if type in TEXTUAL and text_column not in columns:
                raise InvalidTask(f"The dataset has no column {text_column!r}")
            if reference_column is not None and reference_column not in columns:
                raise InvalidTask(f"The dataset has no column {reference_column!r}")
            if type == PREFERENCE:
                if len(output_columns or []) != 2 or len(set(output_columns or [])) != 2:
                    raise InvalidTask("A preference compares two different columns of outputs")
                for column in (*(output_columns or []), *([prompt_column] if prompt_column else [])):
                    if column not in columns:
                        raise InvalidTask(f"The dataset has no column {column!r}")
                if prompt_column in (output_columns or []):
                    raise InvalidTask("The prompt is another column than the outputs")
        if type in (*TABULAR, *COLUMNAR) and text_column is not None:
            raise InvalidTask("A task on a table reads the whole row: it has no text column")
        if multiple and type not in CHOOSING:
            raise InvalidTask("Only a classification of images, sounds, videos or series can allow several labels")
        if max_points is not None and type not in GEOMETRIC:
            raise InvalidTask("Only a task of shapes has a limit of points")
        if max_points is not None and not 3 <= max_points <= MAX_POINTS_LIMIT:
            raise InvalidTask(f"A shape has between 3 and {MAX_POINTS_LIMIT} points at most")
        if scale is not None and type not in SCALED:
            raise InvalidTask("Only a regression or a rating has a scale")
        if type not in (TEXT_TO_TEXT, PREFERENCE) and instruction is not None:
            raise InvalidTask("Only a text to text task or a preference has an instruction")
        if type != TEXT_TO_TEXT and (reference_column is not None or max_answers is not None):
            raise InvalidTask("Only a text to text task has a reference column or several answers")
        if type != PREFERENCE and (prompt_column is not None or output_columns is not None or criteria is not None):
            raise InvalidTask("Only a preference has a prompt, outputs and criteria")
        if type == PREFERENCE and text_column is not None:
            raise InvalidTask("A preference reads a prompt and two outputs: it has no text column")
        if reference_column is not None and reference_column == text_column:
            raise InvalidTask("The reference is another column than the source")
        if max_answers is not None and not 1 <= max_answers <= MAX_TEXTS:
            raise InvalidTask(f"A row has between 1 and {MAX_TEXTS} answers")
        cleaned = self._checked_labels(type, labels)
        config: dict[str, Any] = {"text_column": text_column} if type in TEXTUAL else {}
        if type == TEXT_TO_TEXT:
            config = {
                "text_column": text_column,
                "reference_column": reference_column,
                "instruction": _instruction(instruction),
                "max_answers": max_answers or 1,
            }
        if type == PREFERENCE:
            config = {
                "prompt_column": prompt_column,
                "output_columns": list(output_columns or []),
                "criteria": _criteria(criteria or []),
                "instruction": _instruction(instruction),
            }
        if type in CHOOSING:
            config = {"multiple": multiple}
        if tracks is not None and type not in REGIONAL:
            raise InvalidTask("Only a task of regions has tracks")
        if type in REGIONAL:
            config = {"tracks": _tracks(tracks or ["Track 1"])}
        if type in GEOMETRIC:
            config = {"max_points": max_points or MAX_POINTS}
        if type in SCALED:
            if scale is None:
                raise InvalidTask("A regression or a rating needs its scale")
            config = _scale_config(scale)
        task = AnnotationTask(
            dataset_id=dataset.id,
            name=task_name,
            type=type,
            config=config,
            created_by=actor.user_id,
            created_by_username=actor.username,
        )
        self._annotations.add_task(task)
        await self._annotations.flush()
        if type == PREFERENCE:
            cleaned = [
                (LabelInput(label, describe), _label_extras(ENTITY, "text", [], []))
                for label, describe in zip(
                    PREFERENCE_LABELS,
                    (f"{output_columns[0]} is better", f"{output_columns[1]} is better", "Neither is better"),  # ty: ignore[not-subscriptable]
                    strict=True,
                )
            ]
        for position, (label, extras) in enumerate(cleaned):
            self._annotations.add_label(
                AnnotationLabel(
                    task_id=task.id, name=label.name, description=label.description, position=position, **extras
                )
            )
        await self._annotations.commit()
        return await self._view(task, dataset, await self._access.role(actor, dataset))

    @staticmethod
    def _checked_labels(type: str, labels: list[LabelInput]) -> list[tuple[LabelInput, dict[str, Any]]]:
        """The labels of a new task with what each one is given. Questions have none, and only an extraction of
        entities has kinds, types of value, formats and examples."""
        if type in ("qa", "regression", "image_vqa", "text_to_text", PREFERENCE, *RATING, *CAPTIONING) and labels:
            raise InvalidTask("A task of this kind has no labels")
        if (
            type
            in (
                "row_label",
                "cell_review",
                "column_schema",
                *CHOOSING,
                *GEOMETRIC,
                "image_keypoints",
                "audio_segments",
                "video_segments",
                "video_tracking",
                "timeseries_segments",
            )
            and not labels
        ):
            raise InvalidTask(
                "A task of this kind needs labels: the labels of the rows, the problems, the roles, the objects "
                "or the points"
            )
        if len(labels) > MAX_LABELS:
            raise InvalidTask(f"A task has at most {MAX_LABELS} labels")
        if type != "ner" and not all(_plain(label) for label in labels):
            raise InvalidTask("Only an extraction of entities has kinds, types of value, formats and examples")
        cleaned = [
            (
                LabelInput(_clean(label.name, "label"), label.description.strip()),
                _label_extras(label.kind, label.value_type, label.formats, label.examples),
            )
            for label in labels
        ]
        if len({label.name.lower() for label, _ in cleaned}) != len(cleaned):
            raise InvalidTask("Two labels have the same name")
        return cleaned

    async def update(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        *,
        name: str | None,
        status: str | None,
        scale: ScaleInput | None = None,
        tracks: list[str] | None = None,
        instruction: str | None = None,
    ) -> TaskView:
        task, dataset = await self._editable(actor, task_id)
        if name is not None:
            name = _clean(name, "task")
            if await self._annotations.name_taken(dataset.id, name, except_id=task.id):
                raise TaskNameTaken
            task.name = name
        if status is not None:
            if status not in (OPEN, CLOSED):
                raise InvalidTask("A task is open or closed")
            task.status = status
        if scale is not None:
            # The values already given stay as they are, even outside of the new scale.
            if task.type not in SCALED:
                raise InvalidTask("Only a regression or a rating has a scale")
            task.config = _scale_config(scale)
        if instruction is not None:
            if task.type not in (TEXT_TO_TEXT, PREFERENCE):
                raise InvalidTask("Only a text to text task or a preference has an instruction")
            task.config = {**task.config, "instruction": _instruction(instruction)}
        if tracks is not None:
            if task.type not in REGIONAL:
                raise InvalidTask("Only a task of regions has tracks")
            kept = _tracks(tracks)
            task.config = {**task.config, "tracks": kept}
            # The regions of a removed track are not removed: they go to the first one.
            await self._annotations.move_regions_to_first_track(task.id, len(kept))
        await self._annotations.commit()
        return await self._view(task, dataset, await self._access.role(actor, dataset))

    async def delete(self, actor: Actor, task_id: uuid.UUID) -> None:
        """The task, its labels and all its answers."""
        task, _ = await self._editable(actor, task_id)
        await self._annotations.delete_task(task)
        await self._annotations.commit()

    # ---- labels

    async def add_label(self, actor: Actor, task_id: uuid.UUID, label: LabelInput) -> AnnotationLabel:
        task, _ = await self._editable(actor, task_id)
        if task.type == "qa":
            raise InvalidTask("A task of questions and answers has no labels")
        if task.type != "ner" and not _plain(label):
            raise InvalidTask("Only an extraction of entities has kinds, types of value, formats and examples")
        name = _clean(label.name, "label")
        extras = _label_extras(label.kind, label.value_type, label.formats, label.examples)
        labels = await self._annotations.labels(task.id)
        if len(labels) >= MAX_LABELS:
            raise InvalidTask(f"A task has at most {MAX_LABELS} labels")
        if any(label.name.lower() == name.lower() for label in labels):
            raise InvalidTask("This task already has a label with this name")
        made = AnnotationLabel(
            task_id=task.id,
            name=name,
            description=label.description.strip(),
            position=max((x.position for x in labels), default=-1) + 1,
            **extras,
        )
        self._annotations.add_label(made)
        await self._annotations.commit()
        return made

    async def _label(self, task: AnnotationTask, label_id: uuid.UUID) -> AnnotationLabel:
        label = next((x for x in await self._annotations.labels(task.id) if x.id == label_id), None)
        if label is None:
            raise LabelNotFound
        return label

    async def update_label(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        label_id: uuid.UUID,
        *,
        name: str | None,
        description: str | None,
        extras: dict[str, Any],
    ) -> AnnotationLabel:
        """Renaming a label changes no answer: they point to its id. `extras`: what an extraction of entities adds
        (kind, type of value, formats, examples), only what is sent."""
        task, _ = await self._editable(actor, task_id)
        label = await self._label(task, label_id)
        if extras:
            if task.type != "ner":
                raise InvalidTask("Only an extraction of entities has kinds, types of value, formats and examples")
            for key, value in _label_extras(
                extras.get("kind", label.kind),
                extras.get("value_type", label.value_type),
                extras.get("formats", label.formats),
                extras.get("examples", label.examples),
            ).items():
                if key in extras:
                    setattr(label, key, value)
        if name is not None:
            name = _clean(name, "label")
            others = [x for x in await self._annotations.labels(task.id) if x.id != label.id]
            if any(x.name.lower() == name.lower() for x in others):
                raise InvalidTask("This task already has a label with this name")
            label.name = name
        if description is not None:
            label.description = description.strip()
        await self._annotations.commit()
        return label

    async def delete_label(self, actor: Actor, task_id: uuid.UUID, label_id: uuid.UUID) -> None:
        """Logical: the answers that use it keep it, it is no longer offered."""
        task, _ = await self._editable(actor, task_id)
        label = await self._label(task, label_id)
        label.deleted_at = datetime.now(UTC)
        await self._annotations.commit()

    # ---- rows and answers

    async def rows(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        *,
        split: str | None,
        offset: int,
        limit: int,
        filter: str = "all",
        sort: str | None = None,
        descending: bool = False,
        min_confidence: float | None = None,
        order: str | None = None,
    ) -> RowsToAnnotate:
        """A window of the rows of a split, each with my answer. A table can be filtered (the rows I answered, or not
        yet) and sorted by a column; the other tasks read a text and are not.

        `min_confidence` hides the proposals of a model that are less sure than that (a proposal that does not say
        how sure it is is kept). `order` (`confidence_asc`, `confidence_desc`) turns the list into a **review**: only
        the rows that have a proposal, the least sure (or the most sure) first, and `total` is how many there are; the
        rows keep their own number (`row_index`). A row I answered stays in the list, so that it does not move."""
        task, dataset, role = await self._load(actor, task_id)
        if filter not in FILTERS:
            raise InvalidTask(f"The filter is one of: {', '.join(FILTERS)}")
        if order is not None and order not in REVIEW_ORDERS:
            raise InvalidTask(f"The order is one of: {', '.join(REVIEW_ORDERS)}")
        if min_confidence is not None and not 0 <= min_confidence <= 1:
            raise InvalidTask("A confidence is between 0 and 1")
        if task.type in COLUMNAR:
            raise InvalidTask("This task describes the columns: it has no rows to answer")
        if order is not None and (filter != "all" or sort):
            raise InvalidTask("A review by confidence is not filtered or sorted by a column")
        if filter == "flagged":
            # The rows where I flagged a cell are the ones I answered: a review is never answered with nothing.
            if task.type != "cell_review":
                raise InvalidTask("Only a review of cells has flagged rows")
            filter = "done"
        if task.type not in ELEMENTS and task.type not in TABULAR and (filter != "all" or sort):
            raise InvalidTask("Only the rows of a table can be filtered and sorted")
        if task.type in ELEMENTS and (filter != "all" or sort):
            raise InvalidTask("Only the rows of a table can be filtered and sorted")
        if order is None:
            page = await self._window_of(actor, task, dataset, split, offset, limit, filter, sort, descending)
            return await self._proposed(actor, task, role, page, min_confidence)
        return await self._reviewed(actor, task, dataset, role, split, offset, limit, min_confidence, order)

    async def _window_of(
        self,
        actor: Actor,
        task: AnnotationTask,
        dataset: Dataset,
        split: str | None,
        offset: int,
        limit: int,
        filter: str,
        sort: str | None,
        descending: bool,
    ) -> RowsToAnnotate:
        """The rows of a window, each with my answer, whatever the kind of task (and no proposal yet)."""
        if task.type in ELEMENTS:
            return await self._element_rows(actor, task, dataset, split, offset, limit)
        if task.type in TABULAR:
            return await self._table_rows(actor, task, dataset, split, offset, limit, filter, sort, descending)
        page = await self._reading.rows(
            actor,
            dataset.owner,
            dataset.name,
            split=split,
            number=None,
            offset=offset,
            limit=min(limit, MAX_ROWS_PAGE),
            query=None,
        )
        names = [c.name for c in page.columns]
        views = await self._views(
            await self._annotations.mine_in(task.id, actor.user_id, page.split, offset, offset + len(page.rows))
        )
        if task.type == PREFERENCE:
            prompt, first, second = self.preference_columns(task, names)
            rows = [
                RowToAnnotate(
                    page.split,
                    offset + i,
                    str(row[prompt] or "") if prompt is not None else "",
                    views.get(offset + i),
                    outputs=[str(row[first] or ""), str(row[second] or "")],
                    shown_first=shown_first_of(task.id, page.split, offset + i, actor.user_id),
                )
                for i, row in enumerate(page.rows)
            ]
            return RowsToAnnotate(page.split, page.splits, page.total, rows)
        column = self._column_index(task, names)
        reference = task.config.get("reference_column") if task.type == TEXT_TO_TEXT else None
        ref = names.index(reference) if reference in names else None
        rows = [
            RowToAnnotate(
                page.split,
                offset + i,
                str(row[column] or ""),
                views.get(offset + i),
                reference=str(row[ref] or "") if ref is not None else None,
            )
            for i, row in enumerate(page.rows)
        ]
        return RowsToAnnotate(page.split, page.splits, page.total, rows)

    async def _reviewed(
        self,
        actor: Actor,
        task: AnnotationTask,
        dataset: Dataset,
        role: str | None,
        split: str | None,
        offset: int,
        limit: int,
        min_confidence: float | None,
        order: str,
    ) -> RowsToAnnotate:
        """The rows that have a proposal, by confidence: the window is found in the list of the proposals, then each row
        is read where it is in the dataset."""
        if role not in ANNOTATORS:
            raise NotAllowed
        first = await self._window_of(actor, task, dataset, split, 0, 1, "all", None, False)
        if not first.splits:
            return first
        ranked = await self._proposals.ranked(
            task.id, first.split, min_confidence=min_confidence, descending=order == "confidence_desc"
        )
        left = await self._proposals.left(task.id, actor.user_id, first.split, min_confidence)
        rows: list[RowToAnnotate] = []
        columns: list[str] = []
        for row_index in ranked[offset : offset + min(limit, MAX_ROWS_PAGE)]:
            one = await self._window_of(actor, task, dataset, first.split, row_index, 1, "all", None, False)
            rows.extend(r for r in one.rows if r.row_index == row_index)
            columns = columns or one.columns
        page = RowsToAnnotate(first.split, first.splits, len(ranked), rows, columns, left)
        return await self._proposed(actor, task, role, page, min_confidence)

    async def _files(self, task: AnnotationTask, dataset: Dataset) -> tuple[Any, dict[str, list[Any]]]:
        """The version and the elements of a task by split: the images, the sounds, the videos or the series."""
        if task.type in IMAGES:
            return await self._images.latest(dataset)
        return await self._timed.latest(dataset, task.type.split("_")[0])

    async def _element_rows(
        self, actor: Actor, task: AnnotationTask, dataset: Dataset, split: str | None, offset: int, limit: int
    ) -> RowsToAnnotate:
        """A window of the elements of a split (images, sounds, videos, series), each with my answer."""
        version, found = await self._files(task, dataset)
        splits = list(found)
        if version is None or not splits:
            return RowsToAnnotate("", [], 0, [])
        chosen = split or splits[0]
        if chosen not in found:
            raise RowNotFound
        window = found[chosen][offset : offset + min(limit, MAX_ROWS_PAGE)]
        views = await self._views(
            await self._annotations.mine_in(task.id, actor.user_id, chosen, offset, offset + len(window))
        )
        if task.type in IMAGES:
            refs = await self._images.refs(dataset, version, window)
            rows = [
                RowToAnnotate(chosen, offset + i, "", views.get(offset + i), image=ref) for i, ref in enumerate(refs)
            ]
        elif task.type.startswith("timeseries"):
            series = self._timed.series(window)
            rows = [
                RowToAnnotate(chosen, offset + i, "", views.get(offset + i), series=ref) for i, ref in enumerate(series)
            ]
        else:
            media = await self._timed.media(dataset, version, window)
            rows = [
                RowToAnnotate(chosen, offset + i, "", views.get(offset + i), media=ref) for i, ref in enumerate(media)
            ]
        return RowsToAnnotate(chosen, splits, len(found[chosen]), rows)

    async def _proposed(
        self,
        actor: Actor,
        task: AnnotationTask,
        role: str | None,
        page: RowsToAnnotate,
        min_confidence: float | None = None,
    ) -> RowsToAnnotate:
        """Puts on each row the proposal of a model, for the people who can answer it and have not yet: a proposal is
        shown next to the row, never in `mine`."""
        if role not in ANNOTATORS or not page.rows:
            return page
        found = await self._proposals.active_for(
            task.id, actor.user_id, page.split, [r.row_index for r in page.rows], min_confidence
        )
        if not found:
            return page
        rows = [replace(r, proposal=None if r.mine else found.get(r.row_index)) for r in page.rows]
        return replace(page, rows=rows)

    async def _views(self, mine: dict[int, Annotation]) -> dict[int, AnswerView]:
        ids = [a.id for a in mine.values()]
        spans = await self._annotations.spans_of(ids)
        pairs = await self._annotations.pairs_of(ids)
        cells = await self._annotations.cells_of(ids)
        choices = await self._annotations.choices_of(ids)
        captions = await self._annotations.captions_of(ids)
        objects = await self._annotations.objects_of(ids)
        keypoints = await self._annotations.keypoints_of(ids)
        regions = await self._annotations.regions_of(ids)
        tracks = await self._annotations.object_tracks_of(ids)
        return {
            i: AnswerView(
                a,
                spans.get(a.id, []),
                [PairView(p, s) for p, s in pairs.get(a.id, [])],
                [],
                cells.get(a.id, []),
                [],
                choices.get(a.id, []),
                captions.get(a.id, []),
                objects.get(a.id, []),
                keypoints.get(a.id, []),
                regions.get(a.id, []),
                tracks.get(a.id, []),
            )
            for i, a in mine.items()
        }

    async def window(
        self, actor: Actor, task: AnnotationTask, dataset: Dataset, split: str, offset: int, limit: int
    ) -> tuple[list[str], list[list[Any]], int | None]:
        """Rows of a split as the actor may read them: the names of the columns, the rows, and the index of the column
        of text of the task (None for a table). For the services next to this one."""
        page = await self._read(actor, dataset, split, offset, limit)
        if page.split != split:
            raise RowNotFound
        names = [c.name for c in page.columns]
        column = None if task.type in (*TABULAR, PREFERENCE) else self._column_index(task, names)
        return names, page.rows, column

    async def row_counts(self, task: AnnotationTask, dataset: Dataset) -> dict[str, int]:
        """How many rows each split of the dataset has for this task: the rows of a table, or the images."""
        if task.type in ELEMENTS:
            _, found = await self._files(task, dataset)
            return {split: len(files) for split, files in found.items()}
        if task.type in COLUMNAR:
            version = await self._versions.latest(dataset.id)
            return {COLUMN_SPLIT: len(await self._versions.columns(version.id))} if version else {}
        version = await self._versions.latest(dataset.id)
        return {s.name: s.rows for s in splits_of(await self._versions.files(version.id))} if version else {}

    async def column_names(self, dataset: Dataset) -> list[str]:
        """The names of the columns of the latest version, in order: the place of a column is its row."""
        version = await self._versions.latest(dataset.id)
        return [c.name for c in await self._versions.columns(version.id)] if version else []

    async def column_samples(self, actor: Actor, dataset: Dataset, picked: list[int]) -> list[ColumnSample]:
        """The columns at these places, each with a few of its different values, read from the first rows as the actor
        may read them. A preannotator is given these, never the whole table."""
        version = await self._versions.latest(dataset.id)
        if version is None:
            return []
        columns = await self._versions.columns(version.id)
        page = await self._read(actor, dataset, None, 0, COLUMN_SAMPLE_ROWS)
        where = {c.name: i for i, c in enumerate(page.columns)}
        out: list[ColumnSample] = []
        for place in picked:
            if not 0 <= place < len(columns):
                continue
            column = columns[place]
            values: list[str] = []
            index = where.get(column.name)
            for row in page.rows if index is not None else []:
                cell = row[index]
                if cell is None or (text := str(cell).strip()) == "" or text[:COLUMN_SAMPLE_CHARS] in values:
                    continue
                values.append(text[:COLUMN_SAMPLE_CHARS])
                if len(values) >= COLUMN_SAMPLE_VALUES:
                    break
            out.append(ColumnSample(column.name, column.dtype, column.value_type, column.description, values))
        return out

    async def signed_images(
        self, task: AnnotationTask, dataset: Dataset, split: str, offset: int, limit: int, expires_in: int
    ) -> list[SignedImage]:
        """The images of rows `offset` to `offset + limit` of a split, each with an address that opens it for
        `expires_in` seconds. For the services next to this one: who may read them is for the caller to have checked."""
        _, found = await self._files(task, dataset)
        return await self._images.signed(found.get(split, [])[offset : offset + limit], expires_in)

    async def signed_media(
        self, task: AnnotationTask, dataset: Dataset, split: str, offset: int, limit: int, expires_in: int
    ) -> list[SignedMedia]:
        """The sounds or the videos of rows `offset` to `offset + limit` of a split, each with a signed address."""
        _, found = await self._files(task, dataset)
        return await self._timed.signed(found.get(split, [])[offset : offset + limit], expires_in)

    async def signed_series(
        self, task: AnnotationTask, dataset: Dataset, split: str, offset: int, limit: int, expires_in: int
    ) -> list[SignedSeries]:
        """The series of rows `offset` to `offset + limit` of a split, each with a signed address of its file."""
        _, found = await self._files(task, dataset)
        return await self._timed.signed_series(found.get(split, [])[offset : offset + limit], expires_in)

    async def views_of(self, answers: list[Annotation]) -> list[AnswerView]:
        """The answers as they are read, in the order they were given (for the services next to this one)."""
        views = await self._views(dict(enumerate(answers)))
        return [views[i] for i in range(len(answers))]

    async def _read(self, actor: Actor, dataset: Dataset, split: str | None, offset: int, limit: int):  # noqa: ANN202
        return await self._reading.rows(
            actor, dataset.owner, dataset.name, split=split, number=None, offset=offset, limit=limit, query=None
        )

    async def _table_rows(
        self,
        actor: Actor,
        task: AnnotationTask,
        dataset: Dataset,
        split: str | None,
        offset: int,
        limit: int,
        filter: str,
        sort: str | None,
        descending: bool,
    ) -> RowsToAnnotate:
        limit = min(limit, MAX_TABLE_PAGE)
        plain = filter == "all" and not sort
        page = await self._read(actor, dataset, split, offset if plain else 0, limit if plain else 1)
        if not page.splits:
            return RowsToAnnotate("", [], 0, [])
        names = [c.name for c in page.columns]
        picked: list[tuple[int, list[Any]]]
        if plain:
            picked, count = [(offset + i, row) for i, row in enumerate(page.rows)], page.total
        else:
            done = await self._annotations.submitted_rows(task.id, actor.user_id, page.split)
            version = await self._versions.latest(dataset.id)
            nulls = set(version.null_tokens) if version else set()
            picked, count = await self._filtered(
                actor, dataset, page.split, names, page.total, done, nulls, offset, limit, filter, sort, descending
            )
        views = await self._views(
            await self._annotations.mine_at(task.id, actor.user_id, page.split, [i for i, _ in picked])
        )
        rows = [RowToAnnotate(page.split, i, "", views.get(i), row) for i, row in picked]
        return RowsToAnnotate(page.split, page.splits, count, rows, names)

    async def _filtered(
        self,
        actor: Actor,
        dataset: Dataset,
        split: str,
        names: list[str],
        total: int,
        done: list[int],
        nulls: set[str],
        offset: int,
        limit: int,
        filter: str,
        sort: str | None,
        descending: bool,
    ) -> tuple[list[tuple[int, list[Any]]], int]:
        """The window asked for among the rows that pass the filter, in the order asked, and how many pass it."""
        answered = set(done)
        if sort:
            if sort not in names:
                raise InvalidTask(f"The dataset has no column {sort!r}")
            if total > MAX_SORT_ROWS:
                raise InvalidTask(f"A split of more than {MAX_SORT_ROWS} rows cannot be sorted")
            column = names.index(sort)
            every: list[tuple[int, list[Any]]] = []
            while len(every) < total:
                chunk = await self._read(actor, dataset, split, len(every), MAX_TABLE_PAGE)
                if not chunk.rows:
                    break
                first = len(every)
                every.extend((first + i, row) for i, row in enumerate(chunk.rows))
            kept = [r for r in every if filter == "all" or (r[0] in answered) == (filter == "done")]
            # The missing values come last, whichever way the column is sorted.
            present = [r for r in kept if not _missing(r[1][column], nulls)]
            absent = [r for r in kept if _missing(r[1][column], nulls)]
            present.sort(key=lambda r: _sort_key(r[1][column]), reverse=descending)
            ordered = present + absent
            return ordered[offset : offset + limit], len(ordered)
        if filter == "done":
            wanted = done[offset : offset + limit]
            found: list[tuple[int, list[Any]]] = []
            start = 0
            while start < len(wanted):
                end = start
                while end + 1 < len(wanted) and wanted[end + 1] == wanted[end] + 1:
                    end += 1
                chunk = await self._read(actor, dataset, split, wanted[start], end - start + 1)
                found.extend(zip(wanted[start : end + 1], chunk.rows, strict=False))
                start = end + 1
            return found, len(done)
        # What is left to do: the row where the `offset`th of them stands, then the rows nobody answered.
        first = offset
        for index in done:
            if index > first:
                break
            first += 1
        todo: list[tuple[int, list[Any]]] = []
        position = first
        while len(todo) < limit and position < total:
            chunk = await self._read(actor, dataset, split, position, limit)
            if not chunk.rows:
                break
            todo.extend((position + i, r) for i, r in enumerate(chunk.rows) if position + i not in answered)
            position += len(chunk.rows)
        return todo[:limit], total - len(done)

    @staticmethod
    def _column_index(task: AnnotationTask, columns: list[str]) -> int:
        column = task.config.get("text_column")
        if column not in columns:
            raise InvalidTask(f"The column {column!r} of this task is no longer in the dataset")
        return columns.index(column)

    @staticmethod
    def preference_columns(task: AnnotationTask, columns: list[str]) -> tuple[int | None, int, int]:
        """Where the prompt (if the task has one) and the two outputs of a preference are in the columns."""
        prompt = task.config.get("prompt_column")
        first, second = task.config.get("output_columns") or ["", ""]
        for column in (first, second, *([prompt] if prompt else [])):
            if column not in columns:
                raise InvalidTask(f"The column {column!r} of this task is no longer in the dataset")
        return (columns.index(prompt) if prompt else None), columns.index(first), columns.index(second)

    async def _text_of(
        self, actor: Actor, task: AnnotationTask, dataset: Dataset, split: str, row: int
    ) -> tuple[str, int]:
        page = await self._reading.rows(
            actor, dataset.owner, dataset.name, split=split, number=None, offset=row, limit=1, query=None
        )
        if page.split != split or not page.rows:
            raise RowNotFound
        names = [c.name for c in page.columns]
        version = await self._versions.latest(dataset.id)
        if task.type == PREFERENCE:
            # What is fingerprinted: the prompt and the two outputs, which an answer is about.
            prompt, first, second = self.preference_columns(task, names)
            cells = page.rows[0]
            text = preference_text(
                str(cells[prompt] or "") if prompt is not None else "",
                str(cells[first] or ""),
                str(cells[second] or ""),
            )
            return text, version.number if version else 0
        text = page.rows[0][self._column_index(task, names)]
        return str(text or ""), version.number if version else 0

    async def _row_of(
        self, actor: Actor, dataset: Dataset, split: str, row: int
    ) -> tuple[list[str], list[Any], int, str | None, list[DatasetColumn]]:
        """A whole row of a table: its columns, its cells, the version number, its key if the dataset has one, and what
        the schema of the dataset says of its columns."""
        page = await self._read(actor, dataset, split, row, 1)
        if page.split != split or not page.rows:
            raise RowNotFound
        names = [c.name for c in page.columns]
        version = await self._versions.latest(dataset.id)
        key = None
        schema = await self._versions.columns(version.id) if version is not None else []
        keys = [c.name for c in schema if c.is_row_key and c.name in names]
        if keys:
            key = str(page.rows[0][names.index(keys[0])])
        return names, page.rows[0], version.number if version else 0, key, schema

    async def answer(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        split: str,
        row_index: int,
        *,
        body: AnswerBody,
        status: str,
        proposal_id: uuid.UUID | None = None,
        decision_ms: int | None = None,
    ) -> AnswerView:
        """My answer to a row: made, or replaced (sending the same thing twice changes nothing). What it holds
        depends on the kind of task, and the passages are checked against the text of the row, which the server
        reads itself.

        `proposal_id` says "this answer is about that proposal of a model". The client never says whether it kept or
        corrected it: the server compares the answer with the proposal, keeps where the answer comes from, and when
        the answer is submitted, makes the decision (once: it does not change)."""
        task, dataset, role = await self._load(actor, task_id)
        if role not in ANNOTATORS:
            raise NotAllowed
        if task.status != OPEN:
            raise TaskClosed
        if status not in (DRAFT, SUBMITTED):
            raise InvalidTask("An answer is a draft or submitted")
        labels = {label.id: label for label in await self._annotations.labels(task.id)}
        row_key: str | None = None
        names: list[str] = []
        cells: list[Any] = []
        schema: list[DatasetColumn] = []
        if task.type in ELEMENTS:
            text, number, limit = await self._element_of(task, dataset, split, row_index)
        elif task.type in TABULAR:
            names, cells, number, row_key, schema = await self._row_of(actor, dataset, split, row_index)
            text = json.dumps(cells, ensure_ascii=False, default=str)  # what is fingerprinted: the whole row
        else:
            text, number = await self._text_of(actor, task, dataset, split, row_index)
        label_id: uuid.UUID | None = None
        criteria: list[str] = []
        shown_first: str | None = None
        value: Decimal | None = None
        spans: list[AnnotationSpan] = []
        pairs: list[tuple[QaPair, list[QaSource]]] = []
        warnings: list[ValueWarning] = []
        flagged: list[AnnotationCell] = []
        cell_warnings: list[CellWarning] = []
        choices: list[AnnotationChoice] = []
        captions: list[AnnotationCaption] = []
        objects: list[ImageObject] = []
        keypoints: list[ImageKeypoint] = []
        regions: list[tuple[AnnotationRegion, list[uuid.UUID]]] = []
        object_tracks: list[tuple[AnnotationTrack, list[TrackKeyframe]]] = []
        if task.type not in REGIONAL and body.regions is not None:
            raise InvalidTask("Only a task of regions is answered with regions")
        if task.type not in TRACKING and body.tracks is not None:
            raise InvalidTask("Only a task of tracking is answered with tracks")
        if task.type in ELEMENTS:
            if body.spans is not None or (body.value is not None and task.type not in RATING) or body.cells is not None:
                raise InvalidTask(
                    "An answer on an element holds labels, descriptions, questions, shapes, points or a rating"
                )
        elif body.labels is not None or (body.captions is not None and task.type != TEXT_TO_TEXT):
            raise InvalidTask(
                "Only an answer on an image, a sound, a video or a series holds several labels or descriptions"
            )
        if task.type not in GEOMETRIC and body.objects is not None:
            raise InvalidTask("Only a task of shapes is answered with shapes")
        if task.type != "image_keypoints" and body.keypoints is not None:
            raise InvalidTask("Only a task of keypoints is answered with points")
        if task.type not in SCALED and body.value is not None:
            raise InvalidTask("Only a regression or a rating is answered with a number")
        if task.type != "cell_review" and body.cells is not None:
            raise InvalidTask("Only a review of cells is answered with cells")
        if task.type in GEOMETRIC:
            if (
                body.label_id is not None
                or body.labels is not None
                or body.pairs is not None
                or body.captions is not None
            ):
                raise InvalidTask("Shapes are answered with shapes, each one with its label")
            objects = self._objects(task, body.objects or [], labels)
        elif task.type == "image_keypoints":
            if (
                body.label_id is not None
                or body.labels is not None
                or body.pairs is not None
                or body.captions is not None
            ):
                raise InvalidTask("Keypoints are answered with points")
            keypoints = self._keypoints(body.keypoints or [], labels)
        elif task.type in REGIONAL:
            if body.label_id is not None or body.labels is not None or body.pairs is not None or body.captions:
                raise InvalidTask("Stretches are answered with regions, each one with its label or its text")
            regions = self._regions(task, body.regions or [], labels, limit)
        elif task.type in TRACKING:
            if body.label_id is not None or body.labels is not None or body.pairs is not None or body.captions:
                raise InvalidTask("Objects are followed with tracks, each one with its label")
            object_tracks = self._object_tracks(body.tracks or [], labels, limit)
        elif task.type in CHOOSING:
            if body.pairs is not None or body.captions is not None:
                raise InvalidTask("A classification is answered with a label")
            label_id, choices = self._image_labels(task, body, labels, status)
        elif task.type in CAPTIONING:
            if body.label_id is not None or body.labels is not None or body.pairs is not None:
                raise InvalidTask("An image is described with captions")
            captions = self._captions(body.captions, status)
        elif task.type == "image_vqa":
            if body.label_id is not None or body.labels is not None or body.captions is not None:
                raise InvalidTask("Questions are answered with pairs")
            if any(p.answer_span is not None or p.sources for p in body.pairs or []):
                raise InvalidTask("An image has no passages: an answer is typed")
            pairs = self._pairs(body.pairs or [], "")
        elif task.type in ("classification", "row_label"):
            if body.spans is not None or body.pairs is not None:
                raise InvalidTask("A classification is answered with a label")
            if body.label_id is not None:
                if body.label_id not in labels:
                    raise LabelNotFound
                label_id = body.label_id
            elif status == SUBMITTED:
                raise InvalidTask("A submitted answer needs a label")
        elif task.type == TEXT_TO_TEXT:
            if body.label_id is not None or body.spans is not None or body.pairs is not None:
                raise InvalidTask("A text to text task is answered with texts")
            captions = self._texts(task, body.captions, status)
        elif task.type == PREFERENCE:
            if body.spans is not None or body.pairs is not None or body.captions:
                raise InvalidTask("A preference is answered with which output is better")
            if body.label_id is not None:
                if body.label_id not in labels:
                    raise LabelNotFound
                label_id = body.label_id
            elif status == SUBMITTED:
                raise InvalidTask("A submitted answer says which output is better, or that neither is")
            criteria = self._chosen_criteria(task, body.criteria)
            shown_first = shown_first_of(task.id, split, row_index, actor.user_id)
        elif task.type == "ner":
            if body.label_id is not None or body.pairs is not None:
                raise InvalidTask("An extraction is answered with passages")
            spans, warnings = self._spans(body.spans or [], text, labels)
        elif task.type == "qa":
            if body.label_id is not None or body.spans is not None:
                raise InvalidTask("Questions are answered with pairs")
            pairs = self._pairs(body.pairs or [], text)
        elif task.type in RATING:
            if body.label_id is not None or body.labels is not None or body.pairs is not None or body.captions:
                raise InvalidTask("A rating is answered with a number")
            value = self._checked_value(task, body.value, status)
        elif task.type == "regression":
            if body.label_id is not None or body.spans is not None or body.pairs is not None:
                raise InvalidTask("A regression is answered with a number")
            value = self._checked_value(task, body.value, status)
        elif task.type == "cell_review":
            if body.label_id is not None or body.spans is not None or body.pairs is not None:
                raise InvalidTask("A review is answered with the cells that are flagged")
            flagged, cell_warnings = self._cells(body.cells or [], names, cells, labels, schema, status)
        proposal = await self._linked(actor, task, split, row_index, proposal_id)
        origin, run_id, given = "human", None, proposal_diff.payload_of(body)
        if proposal is not None:
            run_id = proposal.run_id
            origin = "model_accepted" if proposal_diff.same(proposal.payload, given) else "model_edited"
        annotation = await self._annotations.put(
            {
                "task_id": task.id,
                "split": split,
                "row_index": row_index,
                "annotator": actor.user_id,
                "annotator_username": actor.username,
                "version_number": number,
                "text_sha256": fingerprint(text),
                "status": status,
                "source": HUMAN,
                "label_id": label_id,
                "reason": (body.reason or "").strip() or None,
                "criteria": criteria,
                "shown_first": shown_first,
                "value": value,
                "row_key": row_key,
                "origin": origin,
                "proposal_id": proposal.id if proposal else None,
                "run_id": run_id,
            }
        )
        if proposal is not None and proposal_id is not None and status == SUBMITTED:
            await self._decide(actor, task, dataset, proposal, given, decision_ms)
        await self._annotations.replace_content(annotation.id, spans, pairs)
        await self._annotations.replace_cells(annotation.id, flagged)
        await self._annotations.replace_image_content(annotation.id, choices, captions)
        await self._annotations.replace_shapes(annotation.id, objects, keypoints)
        await self._annotations.replace_regions(annotation.id, regions)
        await self._annotations.replace_object_tracks(annotation.id, object_tracks)
        await self._annotations.commit()
        return AnswerView(
            annotation,
            spans,
            [PairView(p, s) for p, s in pairs],
            warnings,
            flagged,
            cell_warnings,
            choices,
            captions,
            objects,
            keypoints,
            regions,
            object_tracks,
        )

    @staticmethod
    def _object_tracks(
        given: list[TrackInput], labels: dict[uuid.UUID, AnnotationLabel], limit: Decimal | None
    ) -> list[tuple[AnnotationTrack, list[TrackKeyframe]]]:
        """The objects followed through a video. The server checks them: a label of the task, a box inside the frame,
        a time inside the video, one keyframe at a time at most, and at least one keyframe where the object is seen.
        The keyframes are kept in the order of their time."""
        if len(given) > MAX_OBJECT_TRACKS:
            raise InvalidTask(f"An answer has at most {MAX_OBJECT_TRACKS} tracks")
        if sum(len(t.keyframes) for t in given) > MAX_ALL_KEYFRAMES:
            raise InvalidTask(f"An answer has at most {MAX_ALL_KEYFRAMES} keyframes")
        out: list[tuple[AnnotationTrack, list[TrackKeyframe]]] = []
        for item in given:
            if item.label_id not in labels:
                raise LabelNotFound
            if len(item.keyframes) > MAX_KEYFRAMES:
                raise InvalidTask(f"A track has at most {MAX_KEYFRAMES} keyframes")
            frames: dict[Decimal, TrackKeyframe] = {}
            for k in item.keyframes:
                if not k.t.is_finite() or not all(math.isfinite(v) for v in k.box):
                    raise InvalidTask("A keyframe is made of numbers")
                t = k.t.quantize(Decimal("0.0001"))
                x1, y1, x2, y2 = k.box
                if t < 0 or (limit is not None and t > limit):
                    raise InvalidTask(f"A keyframe is within the video, from 0 to {limit} s")
                if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                    raise InvalidTask("A box has its corners in the frame, from 0 to 1, the first before the second")
                if t in frames:
                    raise InvalidTask("A track has one keyframe at a time")
                frames[t] = TrackKeyframe(t=t, x1=x1, y1=y1, x2=x2, y2=y2, outside=k.outside)
            if not any(not f.outside for f in frames.values()):
                raise InvalidTask("A track has a keyframe where the object is seen")
            track = AnnotationTrack(
                position=len(out), label_id=item.label_id, reason=(item.reason or "").strip() or None
            )
            out.append((track, sorted(frames.values(), key=lambda f: f.t)))
        return out

    @staticmethod
    def _regions(
        task: AnnotationTask, given: list[RegionInput], labels: dict[uuid.UUID, AnnotationLabel], limit: Decimal | None
    ) -> list[tuple[AnnotationRegion, list[uuid.UUID]]]:
        """The stretches of an element. The server checks them: inside the element, long enough, on a track of the task,
        with a label of the task. A stretch with nothing to say (no label for a segment, neither a label nor a text for
        a transcription) is left out, as the interface does. They may overlap."""
        if len(given) > MAX_REGIONS:
            raise InvalidTask(f"An answer has at most {MAX_REGIONS} regions")
        tracks = len(task.config.get("tracks") or [None])
        series = task.type.startswith("timeseries")
        shortest = Decimal(1) if series else MIN_REGION
        out: list[tuple[AnnotationRegion, list[uuid.UUID]]] = []
        for item in given:
            start, end = item.start, item.end
            if not (start.is_finite() and end.is_finite()):
                raise InvalidTask("A region starts and ends at a number")
            start, end = start.quantize(Decimal("0.0001")), end.quantize(Decimal("0.0001"))
            if start < 0 or end - start < shortest:
                raise InvalidTask(
                    f"A region starts at 0 or after, and lasts {'one point' if series else '0.05 s'} at least"
                )
            if limit is not None and end > limit:
                raise InvalidTask(f"A region ends within the element, at {limit} at the latest")
            if not 0 <= item.track < tracks:
                raise InvalidTask(f"The track of a region is between 0 and {tracks - 1}")
            ids = list(dict.fromkeys(item.label_ids))
            if len(ids) > 1:
                raise InvalidTask("A region has one label")
            if any(i not in labels for i in ids):
                raise LabelNotFound
            text = (item.text or "").strip()
            if len(text) > MAX_REGION_TEXT:
                raise InvalidTask(f"The text of a region has at most {MAX_REGION_TEXT} characters")
            if (
                task.type == "audio_transcription"
                and not (text or ids)
                or task.type != "audio_transcription"
                and not ids
            ):
                continue
            if task.type != "audio_transcription" and text:
                raise InvalidTask("Only a transcription has the text of a region")
            out.append(
                (
                    AnnotationRegion(
                        position=len(out),
                        start=start,
                        end=end,
                        track=item.track,
                        text=text or None,
                        reason=(item.reason or "").strip() or None,
                    ),
                    ids,
                )
            )
        return out

    @staticmethod
    def _objects(
        task: AnnotationTask, given: list[ObjectInput], labels: dict[uuid.UUID, AnnotationLabel]
    ) -> list[ImageObject]:
        """The shapes of an image. The server checks the geometry: points inside the image, at least 3 for a polygon and
        2 for a line, no more than the task allows. The shape is kept as it was drawn."""
        if len(given) > MAX_OBJECTS:
            raise InvalidTask(f"An image has at most {MAX_OBJECTS} shapes")
        line = task.type == "image_polyline"
        fewest = 2 if line else 3
        most = int(task.config.get("max_points", MAX_POINTS))
        out: list[ImageObject] = []
        for position, item in enumerate(given):
            if item.label_id not in labels:
                raise LabelNotFound
            if not fewest <= len(item.points) <= most:
                raise InvalidTask(f"A {'line' if line else 'polygon'} has between {fewest} and {most} points")
            if any(not (math.isfinite(x) and math.isfinite(y) and 0 <= x <= 1 and 0 <= y <= 1) for x, y in item.points):
                raise InvalidTask("The points of a shape are fractions of the image, between 0 and 1")
            out.append(
                ImageObject(
                    position=position,
                    label_id=item.label_id,
                    kind="polyline" if line else "polygon",
                    points=[[x, y] for x, y in item.points],
                    reason=(item.reason or "").strip() or None,
                )
            )
        return out

    @staticmethod
    def _keypoints(given: list[KeypointInput], labels: dict[uuid.UUID, AnnotationLabel]) -> list[ImageKeypoint]:
        """The points of the instances of an image: each one of a label of the task, once per instance."""
        if len(given) > MAX_INSTANCES * len(labels):
            raise InvalidTask(f"An image has at most {MAX_INSTANCES} instances")
        seen: set[tuple[int, uuid.UUID]] = set()
        out: list[ImageKeypoint] = []
        for item in given:
            if item.label_id not in labels:
                raise LabelNotFound
            if not 0 <= item.instance < MAX_INSTANCES:
                raise InvalidTask(f"An instance is numbered from 0 to {MAX_INSTANCES - 1}")
            if not (math.isfinite(item.x) and math.isfinite(item.y) and 0 <= item.x <= 1 and 0 <= item.y <= 1):
                raise InvalidTask("A point is a fraction of the image, between 0 and 1")
            if (item.instance, item.label_id) in seen:
                raise InvalidTask("An instance has each of its points once")
            seen.add((item.instance, item.label_id))
            out.append(
                ImageKeypoint(
                    instance=item.instance, label_id=item.label_id, x=item.x, y=item.y, occluded=item.occluded
                )
            )
        return out

    async def _element_of(
        self, task: AnnotationTask, dataset: Dataset, split: str, row: int
    ) -> tuple[str, int, Decimal | None]:
        """The fingerprint of the element of a row (what the answer saw), the version it is in, and how far a region may
        go in it: the duration of a sound or a video, the last point of a series."""
        version, found = await self._files(task, dataset)
        if version is None or split not in found or not 0 <= row < len(found[split]):
            raise RowNotFound
        item = found[split][row]
        if not isinstance(item, Element):
            return item.sha256 or item.storage_key, version.number, None
        if item.series is not None:
            return item.fingerprint, version.number, Decimal(max(item.series.points - 1, 0))
        return item.fingerprint, version.number, Decimal(str(item.file.duration_s or 0))

    @staticmethod
    def _image_labels(
        task: AnnotationTask, body: AnswerBody, labels: dict[uuid.UUID, AnnotationLabel], status: str
    ) -> tuple[uuid.UUID | None, list[AnnotationChoice]]:
        """The label of an image, or its labels when the task allows several."""
        if task.config.get("multiple"):
            if body.label_id is not None:
                raise InvalidTask("This task allows several labels: send `labels`")
            given = list(dict.fromkeys(body.labels or []))
            if not given and status == SUBMITTED:
                raise InvalidTask("A submitted answer needs at least one label")
            if any(i not in labels for i in given):
                raise LabelNotFound
            return None, [AnnotationChoice(label_id=i, position=n) for n, i in enumerate(given)]
        if body.labels is not None:
            raise InvalidTask("This task takes one label: send `label_id`")
        if body.label_id is None:
            if status == SUBMITTED:
                raise InvalidTask("A submitted answer needs a label")
            return None, []
        if body.label_id not in labels:
            raise LabelNotFound
        return body.label_id, []

    @staticmethod
    def _captions(given: list[str] | None, status: str) -> list[AnnotationCaption]:
        """The descriptions of an image: each one a line of text, at least one when submitted."""
        kept = [c.strip() for c in given or [] if c.strip()]
        if not kept and status == SUBMITTED:
            raise InvalidTask("Describe the image")
        if len(kept) > MAX_CAPTIONS or any(len(c) > MAX_CAPTION for c in kept):
            raise InvalidTask(f"An image has at most {MAX_CAPTIONS} descriptions of {MAX_CAPTION} characters")
        return [AnnotationCaption(position=n, text=c) for n, c in enumerate(kept)]

    @staticmethod
    def _chosen_criteria(task: AnnotationTask, given: list[str] | None) -> list[str]:
        """The criteria a person named: some of those of the task, once each, in the order of the task."""
        known = list(task.config.get("criteria") or [])
        named = {c.strip().lower() for c in given or []}
        if len(named) != len(given or []) or any(c not in {k.lower() for k in known} for c in named):
            raise InvalidTask("A criterion is one of those of the task, named once")
        return [k for k in known if k.lower() in named]

    @staticmethod
    def _texts(task: AnnotationTask, given: list[str] | None, status: str) -> list[AnnotationCaption]:
        """What is written for a row: the texts, as many as the task allows (one when it says nothing), none empty."""
        kept = [c.strip() for c in given or [] if c.strip()]
        if not kept and status == SUBMITTED:
            raise InvalidTask("Write the text of the row")
        most = int(task.config.get("max_answers") or 1)
        if len(kept) > most:
            raise InvalidTask(f"This task takes {most} text{'s' if most > 1 else ''} for a row")
        if any(len(c) > MAX_WRITTEN for c in kept):
            raise InvalidTask(f"A text has at most {MAX_WRITTEN} characters")
        return [AnnotationCaption(position=n, text=c) for n, c in enumerate(kept)]

    async def active_proposals(
        self, actor: Actor, task: AnnotationTask, split: str, rows: list[int]
    ) -> dict[int, Proposal]:
        """The proposals of models to show to this person in these rows (for the services next to this one)."""
        return await self._proposals.active_for(task.id, actor.user_id, split, rows)

    async def proposal_for(
        self, actor: Actor, task: AnnotationTask, split: str, row_index: int, proposal_id: uuid.UUID | None
    ) -> Proposal | None:
        """The proposal an answer is about (for the services next to this one): see `answer`."""
        return await self._linked(actor, task, split, row_index, proposal_id)

    async def record_decision(
        self,
        actor: Actor,
        task: AnnotationTask,
        dataset: Dataset,
        proposal: Proposal,
        given: dict[str, Any],
        decision_ms: int | None,
    ) -> None:
        """Makes the decision of a person on a proposal from what they said (for the services next to this one)."""
        await self._decide(actor, task, dataset, proposal, given, decision_ms)

    async def _linked(
        self, actor: Actor, task: AnnotationTask, split: str, row_index: int, proposal_id: uuid.UUID | None
    ) -> Proposal | None:
        """The proposal an answer is about: the one named, or the one my answer to this row was already made from."""
        if proposal_id is None:
            mine = await self._annotations.mine(task.id, actor.user_id, split, row_index)
            return await self._proposals.proposal(mine.proposal_id) if mine and mine.proposal_id else None
        proposal = await self._proposals.proposal(proposal_id)
        if proposal is None or (proposal.task_id, proposal.split, proposal.row_index) != (task.id, split, row_index):
            raise ProposalNotFound
        if await self._proposals.decision(proposal.id, actor.user_id) is not None:
            raise ProposalDecided
        return proposal

    async def _decide(
        self,
        actor: Actor,
        task: AnnotationTask,
        dataset: Dataset,
        proposal: Proposal,
        given: dict[str, Any],
        decision_ms: int | None,
    ) -> None:
        """The decision of a person on a proposal, made from what the proposal said and what the answer says."""
        run = await self._proposals.run(proposal.run_id)
        if run is None:  # cannot be: a run is never deleted while its proposals are
            raise ProposalNotFound
        same = proposal_diff.same(proposal.payload, given)
        scale = (float(task.config["min"]), float(task.config["max"])) if task.type in SCALED else None
        self._proposals.add_decision(
            ProposalDecision(
                proposal_id=proposal.id,
                run_id=run.id,
                task_id=task.id,
                annotator=actor.user_id,
                outcome="accepted" if same else "edited",
                model=run.model,
                version=run.version,
                task_type=task.type,
                modality=modality_of(task.type),
                language=dataset.language,
                confidence=proposal.confidence,
                edit_score=proposal_diff.effort(task.type, proposal.payload, given, scale),
                decision_ms=decision_ms,
            )
        )

    @staticmethod
    def _cells(
        given: list[CellInput],
        names: list[str],
        row: list[Any],
        labels: dict[uuid.UUID, AnnotationLabel],
        schema: list[DatasetColumn],
        status: str,
    ) -> tuple[list[AnnotationCell], list[CellWarning]]:
        """The cells flagged in a row. The columns are found by name, the copy of the cell comes from the row, and a
        corrected value that breaks the formats of its column is kept and told (the server checks, the screen shows)."""
        if not given and status == SUBMITTED:
            raise InvalidTask("Flag at least one cell")
        if len({c.column for c in given}) != len(given):
            raise InvalidTask("A column is flagged once in a row")
        by_name = {c.name: c for c in schema}
        cells: list[AnnotationCell] = []
        warnings: list[CellWarning] = []
        for item in sorted(given, key=lambda c: names.index(c.column) if c.column in names else 0):
            if item.column not in names:
                raise InvalidTask(f"The dataset has no column {item.column!r}")
            if item.issue_label_id not in labels:
                raise LabelNotFound
            position = names.index(item.column)
            original = row[position]
            corrected = (item.corrected_value or "").strip() or None
            if corrected is not None and len(corrected) > MAX_CELL:
                raise InvalidTask(f"A corrected value has at most {MAX_CELL} characters")
            cells.append(
                AnnotationCell(
                    column_name=item.column,
                    column_position=position,
                    issue_label_id=item.issue_label_id,
                    original_value=None if original is None else str(original),
                    corrected_value=corrected,
                    reason=(item.reason or "").strip() or None,
                )
            )
            column = by_name.get(item.column)
            if (
                corrected is not None
                and column is not None
                and not matches(corrected, column.formats, column.value_type)
            ):
                warnings.append(CellWarning(item.column, corrected, list(column.formats)))
        return cells, warnings

    @staticmethod
    def _checked_value(task: AnnotationTask, given: Decimal | None, status: str) -> Decimal | None:
        """The number of a regression: within the scale of the task, rounded to six decimals. Not a multiple of the step
        is fine: the field is free."""
        if given is None:
            if status == SUBMITTED:
                raise InvalidTask("A submitted answer needs a number")
            return None
        if not given.is_finite():
            raise InvalidTask("The number must be finite")
        low, high = task.config["min"], task.config["max"]
        if not low <= given <= high:
            raise InvalidTask(f"The number lies within the scale: {low} to {high}")
        return round(given, 6)

    @staticmethod
    def _range(start: int, end: int, text: str) -> tuple[int, int]:
        if not 0 <= start < end <= len(text):
            raise InvalidTask(f"A passage lies within the text: 0 <= start < end <= {len(text)} characters")
        return start, end

    def _spans(
        self, given: list[SpanInput], text: str, labels: dict[uuid.UUID, AnnotationLabel]
    ) -> tuple[list[AnnotationSpan], list[ValueWarning]]:
        """The passages of an extraction. They may overlap, and a passage may carry several labels; only the same
        passage with the same label twice is refused. The copy of the passage comes from the text of the row."""
        if not given:
            raise InvalidTask("Mark at least one passage")
        if len(given) > MAX_SPANS:
            raise InvalidTask(f"An answer has at most {MAX_SPANS} passages")
        seen: set[tuple[int, int, uuid.UUID]] = set()
        spans: list[AnnotationSpan] = []
        warnings: list[ValueWarning] = []
        for item in sorted(given, key=lambda s: (s.start, s.end)):
            label = labels.get(item.label_id)
            if label is None:
                raise LabelNotFound
            start, end = self._range(item.start, item.end, text)
            if (start, end, label.id) in seen:
                raise InvalidTask("The same passage has the same label twice")
            seen.add((start, end, label.id))
            value = (item.value or "").strip() or None
            if value and not matches(value, label.formats, label.value_type):
                warnings.append(
                    ValueWarning(
                        label.id,
                        start,
                        end,
                        value,
                        f"The value does not follow {' or '.join(label.formats)}: it is kept as written",
                    )
                )
            spans.append(
                AnnotationSpan(
                    label_id=label.id,
                    start_char=start,
                    end_char=end,
                    text=text[start:end],
                    value=value,
                    reason=(item.reason or "").strip() or None,
                )
            )
        return spans, warnings

    def _pairs(self, given: list[PairInput], text: str) -> list[tuple[QaPair, list[QaSource]]]:
        """The questions of a row, each with its answer (a passage of the text, or typed) and its sources."""
        if not given:
            raise InvalidTask("Ask at least one question")
        if len(given) > MAX_PAIRS:
            raise InvalidTask(f"An answer has at most {MAX_PAIRS} questions")
        pairs: list[tuple[QaPair, list[QaSource]]] = []
        for position, item in enumerate(given):
            question = item.question.strip()
            if not question:
                raise InvalidTask("A question cannot be empty")
            if item.answer_span is not None:
                start, end = self._range(*item.answer_span, text)
                answer, answer_start, answer_end = text[start:end], start, end
            else:
                answer, answer_start, answer_end = item.answer.strip(), None, None
            if not answer:
                raise InvalidTask("A question needs an answer")
            if len(item.sources) > MAX_SOURCES:
                raise InvalidTask(f"A question has at most {MAX_SOURCES} sources")
            ranges = sorted({self._range(s, e, text) for s, e in item.sources})
            pair = QaPair(
                position=position,
                question=question,
                answer=answer,
                answer_start_char=answer_start,
                answer_end_char=answer_end,
                reason=(item.reason or "").strip() or None,
            )
            pairs.append((pair, [QaSource(start_char=s, end_char=e, text=text[s:e]) for s, e in ranges]))
        return pairs

    async def take_back(self, actor: Actor, task_id: uuid.UUID, split: str, row_index: int) -> None:
        task, _, role = await self._load(actor, task_id)
        if role not in ANNOTATORS:
            raise NotAllowed
        if task.status != OPEN:
            raise TaskClosed
        await self._annotations.remove(task.id, actor.user_id, split, row_index)
        await self._annotations.commit()

    async def progress(self, actor: Actor, task_id: uuid.UUID) -> Progress:
        task, dataset, _ = await self._load(actor, task_id)
        return await self._progress(actor, task, dataset)

    async def _progress(self, actor: Actor, task: AnnotationTask, dataset: Dataset) -> Progress:
        version = await self._versions.latest(dataset.id)
        if task.type in COLUMNAR:
            # Nothing is answered row by row: what counts is the columns that were described.
            described, columns, people = await self._annotations.column_counts(task.id, actor.user_id)
            total = len(await self._versions.columns(version.id)) if version else 0
            return Progress(total, described, described, columns, people, await self._annotations.usage(task.id))
        if task.type in ELEMENTS:
            total = sum(len(files) for files in (await self._files(task, dataset))[1].values())
        else:
            total = sum(s.rows for s in splits_of(await self._versions.files(version.id))) if version else 0
        counts: Any = await self._annotations.counts(task.id, actor.user_id)
        mine, submitted, rows, people = counts
        return Progress(
            total=total,
            mine=mine,
            submitted=submitted,
            answered_rows=rows,
            annotators=people,
            by_label=await self._annotations.usage(task.id),
        )
