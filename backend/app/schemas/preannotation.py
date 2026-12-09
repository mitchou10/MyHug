import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import PreannotationItem
from app.schemas.annotation import LabelOut, ProposalPayload
from app.services.annotations import AnswerBody
from app.services.preannotation_queue import Claim, Failure, Outcome, Selection
from app.services.preannotations import MAX_BATCH, BandStats, BatchResult, ModelStats, ProposalItem, RunView, Stats

RunStatus = Literal["running", "stopped", "done"]


class SelectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["unannotated", "all", "sample"] = Field(
        "unannotated",
        description="`unannotated`: the rows nobody answered yet. `all`: every row. `sample`: `size` of the rows "
        "nobody answered, drawn with `seed` (the same seed gives the same rows)",
    )
    size: int | None = Field(None, ge=1, le=1_000_000, description="With `sample`, and only then")
    seed: int | None = Field(None, ge=0, le=2**31 - 1)


class TrainedVersionIn(BaseModel):
    """A version of a model that the preannotator is asked to use: a model trained on the answers, served by the
    program that trained it."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(pattern=r"^[^/]+/[^/]+$", max_length=255, description="`owner/name` of a model I can read")
    version: int = Field(ge=1)


class RunIn(BaseModel):
    """Opens a run. Either a model that sends its proposals itself (`model`), or a preannotator that is given the work
    (`preannotator`, with the `selection` of rows and its `params`)."""

    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(None, min_length=1, max_length=255, description="The model that made the proposals")
    version: str = Field("", max_length=100, description="Its version: the statistics are told by version")
    expected: int | None = Field(None, ge=0, description="How many proposals are planned, to show how far it is")
    params: dict[str, Any] = Field(
        default_factory=dict,
        description="How the model was run: kept, never read. For a preannotator: the values of its parameters",
    )
    preannotator: str | None = Field(
        None,
        max_length=300,
        pattern=r"^[^/]+/[^/]+$",
        description="`owner/name` of a preannotator that is there and answers this kind of task: the platform gives it "
        "the rows, it takes them by batches and sends its proposals. Then there is no `model`, `version` or `expected`",
    )
    selection: SelectionIn | None = Field(None, description="With a preannotator: which rows it does")
    trained: TrainedVersionIn | None = Field(
        None,
        description="With a preannotator: the version of a model it works with (the one it made when it trained). The "
        "run is then told by that model and that version in the statistics, and the preannotator is given them in its "
        "parameters (`_model`: `{name, version}`)",
    )

    @model_validator(mode="after")
    def _one_way(self) -> "RunIn":
        if self.preannotator is None:
            if self.model is None:
                raise ValueError("A run names its model, or the preannotator that does it")
            if self.selection is not None or self.trained is not None:
                raise ValueError("A selection of rows, or a version to use, is for a run given to a preannotator")
        elif self.model is not None or self.version or self.expected is not None:
            raise ValueError("A run given to a preannotator takes its model and version from it")
        return self

    def to_selection(self) -> Selection:
        s = self.selection or SelectionIn()
        return Selection(s.mode, s.size, s.seed)


class RunPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: RunStatus


class QueueOut(BaseModel):
    """The rows of a run given to a preannotator, by where they are."""

    todo: int
    leased: int = Field(description="Taken by the preannotator, and not answered yet")
    done: int
    failed: int


class FailedItemOut(BaseModel):
    split: str
    row_index: int
    tries: int
    message: str = Field(description="Why this row could not be done")

    @classmethod
    def of(cls, item: PreannotationItem) -> "FailedItemOut":
        return cls(split=item.split, row_index=item.row_index, tries=item.tries, message=item.error or "")


class RunOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    status: Literal["queued", "running", "stopped", "done", "failed", "deleted"]
    model: str
    version: str
    expected: int | None
    params: dict[str, Any]
    started_by_username: str
    created_at: datetime
    updated_at: datetime
    proposals: int = Field(description="The proposals the run holds")
    active: int = Field(description="Those that are still shown: no later run proposed the same row")
    accepted: int
    edited: int
    rejected: int
    can_edit: bool
    preannotator: str | None = Field(None, description="`owner/name`, when the run was given to a preannotator")
    selection: dict[str, Any] = Field(default_factory=dict)
    error: str | None = Field(None, description="Why a run failed")
    queue: "QueueOut | None" = Field(None, description="The rows of a run given to a preannotator")
    preannotator_online: bool | None = Field(
        None, description="Whether that preannotator is there now: a run that goes on without it is waiting"
    )

    @classmethod
    def of(cls, view: RunView) -> "RunOut":
        r = view.run
        return cls(
            id=r.id,
            task_id=r.task_id,
            status=r.status,  # ty: ignore[invalid-argument-type]
            model=r.model,
            version=r.version,
            expected=r.expected,
            params=r.params,
            started_by_username=r.started_by_username,
            created_at=r.created_at,
            updated_at=r.updated_at,
            proposals=view.proposals,
            active=view.active,
            accepted=view.decisions.get("accepted", 0),
            edited=view.decisions.get("edited", 0),
            rejected=view.decisions.get("rejected", 0),
            can_edit=view.can_edit,
            preannotator=view.preannotator,
            selection=r.selection,
            error=r.error,
            queue=QueueOut(**view.queue) if view.queue is not None else None,
            preannotator_online=view.online,
        )


class ProposalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    split: str = Field(min_length=1, max_length=50)
    row_index: int = Field(ge=0)
    payload: ProposalPayload
    confidence: float | None = Field(None, ge=0, le=1, allow_inf_nan=False)

    def to_item(self, body: AnswerBody) -> ProposalItem:
        return ProposalItem(self.split, self.row_index, body, self.confidence)


class BatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: Annotated[list[ProposalIn], Field(min_length=1, max_length=MAX_BATCH)]


class RejectedItem(BaseModel):
    index: int = Field(description="Its place in the batch")
    message: str


class BatchOut(BaseModel):
    created: int
    replaced: int = Field(description="Rows this run had already proposed: replaced, so a batch can be sent again")
    skipped: int = Field(description="Rows somebody already decided on: they no longer change")
    rejected: list[RejectedItem]

    @classmethod
    def of(cls, result: BatchResult) -> "BatchOut":
        return cls(
            created=result.created,
            replaced=result.replaced,
            skipped=result.skipped,
            rejected=[RejectedItem(index=i, message=m) for i, m in result.rejected],
        )


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision_ms: int | None = Field(None, ge=0, le=3_600_000, description="How long you took on the row")


class RejectOut(BaseModel):
    proposal_id: uuid.UUID
    outcome: Literal["rejected"] = "rejected"


class BandStatsOut(BaseModel):
    low: float = Field(description="The proposals at least this sure...")
    high: float = Field(description="...and less sure than this (the last band holds 1)")
    decided: int
    accepted: int
    edited: int
    rejected: int
    accept_rate: float

    @classmethod
    def of(cls, b: BandStats) -> "BandStatsOut":
        return cls(**b.__dict__)


class ModelStatsOut(BaseModel):
    model: str
    version: str
    decided: int
    accepted: int = Field(description="Kept as the model said")
    edited: int = Field(description="Corrected")
    rejected: int
    accept_rate: float
    edit_rate: float
    reject_rate: float
    score: float = Field(description="(accepted + edited / 2) / decided")
    mean_edit_score: float | None = Field(description="How much of a corrected proposal was redone, from 0 to 1")
    mean_decision_ms: float | None
    bands: list[BandStatsOut] = Field(
        default_factory=list,
        description="How the model does by band of how sure it said it was (fifths): the proposals that did not say "
        "it are in none",
    )

    @classmethod
    def of(cls, s: ModelStats) -> "ModelStatsOut":
        fields = {k: v for k, v in s.__dict__.items() if k != "bands"}
        return cls(**fields, bands=[BandStatsOut.of(b) for b in s.bands])


class StatsOut(BaseModel):
    models: list[ModelStatsOut]
    mine_only: bool = Field(description="The numbers are only my own decisions: I do not edit the task")

    @classmethod
    def of(cls, stats: Stats) -> "StatsOut":
        return cls(models=[ModelStatsOut.of(m) for m in stats.models], mine_only=stats.mine_only)


class ClaimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int | None = Field(None, ge=1, le=MAX_BATCH, description="At most this many rows (and its `max_batch`)")


class ClaimImageOut(BaseModel):
    path: str = Field(description="Where the image is in the dataset")
    url: str = Field(
        description="A signed address of the storage that opens this image, and no other, until a little after the "
        "lease ends. Fetch it with a plain GET: it needs no token (and must not be sent one)"
    )
    content_type: str
    width: int | None = Field(description="In pixels, when the file could be read")
    height: int | None


class ClaimMediaOut(BaseModel):
    path: str = Field(description="Where the sound or the video is in the dataset")
    url: str = Field(
        description="A signed address of the storage that opens this file, and no other, until a little after the "
        "lease ends. Fetch it with a plain GET: it needs no token (and must not be sent one)"
    )
    content_type: str
    duration_s: float = Field(description="In seconds")
    sample_rate: int | None = Field(description="A sound or the sound of a video, in Hz")
    channels: int | None
    fps: float | None = Field(description="A video: frames in a second")
    width: int | None = Field(description="A video: in pixels")
    height: int | None


class ClaimSeriesOut(BaseModel):
    path: str = Field(description="Where the file of the series is in the dataset")
    url: str = Field(
        description="A signed address of the storage that opens the file of this series, and no other, until a little "
        "after the lease ends. Fetch it with a plain GET: it needs no token (and must not be sent one)"
    )
    content_type: str
    key: str = Field(description="The name of the series: the path of its file without its suffix")
    points: int
    time_column: str | None = Field(description="The column that holds the time, when the file has one")
    start: datetime | None = Field(description="The first time")
    end: datetime | None = Field(description="The last time")
    freq: str | None = Field(
        description="The step between two points as an ISO 8601 duration, when it is always the same"
    )
    value_columns: list[Any] = Field(description="The columns that hold numbers")


class ClaimColumnOut(BaseModel):
    name: str
    dtype: str = Field(description="What the files hold: string, int, float...")
    value_type: str = Field(description="What the dataset says its values are, if somebody said it")
    description: str = Field(description="What the dataset says of the column, if somebody said it")
    values: list[str] = Field(description="A few different values, read from the first rows (never the whole table)")


class ClaimItemOut(BaseModel):
    split: str
    row_index: int
    ref: str = Field(description="`split:row_index`")
    text: str | None = Field(description="A task on text: the text of the row")
    columns: list[str] | None = Field(description="A task on a table: the names of its columns")
    values: list[Any] | None = Field(description="A task on a table: the cells of the row, in the order of `columns`")
    image: ClaimImageOut | None = Field(None, description="A task on images: the image of the row")
    media: ClaimMediaOut | None = Field(None, description="A task on a sound or a video: the file of the row")
    series: ClaimSeriesOut | None = Field(
        None, description="A task on a series: the file it is read from, and what is known of it"
    )
    column: ClaimColumnOut | None = Field(
        None, description="A task that describes the columns: the column at this place, and a few of its values"
    )


class ClaimTaskOut(BaseModel):
    id: uuid.UUID
    type: str
    config: dict[str, Any] = Field(description="The scale of a regression, for one")


class ClaimOut(BaseModel):
    """A batch of rows for a preannotator. Without work, `lease` is null and `items` is empty."""

    lease: uuid.UUID | None
    run_id: uuid.UUID | None
    expires_at: datetime | None = Field(description="Send the results before: after it, the rows may go to another try")
    task: ClaimTaskOut | None
    labels: list[LabelOut]
    params: dict[str, Any]
    items: list[ClaimItemOut]

    @classmethod
    def of(cls, claim: Claim | None) -> "ClaimOut":
        if claim is None:
            return cls(lease=None, run_id=None, expires_at=None, task=None, labels=[], params={}, items=[])
        return cls(
            lease=claim.lease,
            run_id=claim.run_id,
            expires_at=claim.expires_at,
            task=ClaimTaskOut(id=claim.task.id, type=claim.task.type, config=claim.task.config),
            labels=[LabelOut.of(label) for label in claim.labels],
            params=claim.params,
            items=[
                ClaimItemOut(
                    split=i.split,
                    row_index=i.row_index,
                    ref=f"{i.split}:{i.row_index}",
                    text=i.text,
                    columns=i.columns,
                    values=i.values,
                    image=ClaimImageOut(**i.image.__dict__) if i.image is not None else None,
                    media=ClaimMediaOut(**i.media.__dict__) if i.media is not None else None,
                    series=ClaimSeriesOut(**i.series.__dict__) if i.series is not None else None,
                    column=ClaimColumnOut(**i.column.__dict__) if i.column is not None else None,
                )
                for i in claim.items
            ],
        )


class FailureIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    split: str = Field(min_length=1, max_length=50)
    row_index: int = Field(ge=0)
    message: str = Field(max_length=2000, description="Why this row could not be done")

    def to_failure(self) -> Failure:
        return Failure(self.split, self.row_index, self.message)


class ResultsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lease: uuid.UUID
    proposals: list[ProposalIn] = Field(default_factory=list, max_length=MAX_BATCH)
    failures: list[FailureIn] = Field(default_factory=list, max_length=MAX_BATCH)


class ResultsOut(BaseModel):
    kept: int = Field(description="Proposals kept (new, or replacing the ones of the run)")
    skipped: int = Field(description="Rows somebody already decided on: they no longer change")
    rejected: list[RejectedItem] = Field(description="Proposals that are not valid, by their place in `proposals`")
    failed: int = Field(description="Rows it said it could not do")
    run_status: Literal["queued", "running", "stopped", "done", "failed", "deleted"]

    @classmethod
    def of(cls, outcome: Outcome) -> "ResultsOut":
        return cls(
            kept=outcome.kept,
            skipped=outcome.skipped,
            rejected=[RejectedItem(index=i, message=m) for i, m in outcome.rejected],
            failed=outcome.failed,
            run_status=outcome.run_status,  # ty: ignore[invalid-argument-type]
        )
