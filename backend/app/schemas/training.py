import math
import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config import settings
from app.schemas.annotation import LabelOut
from app.schemas.dataset import UploadFileIn
from app.schemas.evaluation import HardwareIn
from app.schemas.model import CodeIn
from app.schemas.trainer import TrainerOut
from app.services.trainings import Beat, Claim, Holdout, Outcome, Plan


class HoldoutIn(BaseModel):
    """Which rows are kept back to be scored. Without either, the `test` split if the dataset has one, else a fifth of
    the answered rows."""

    model_config = ConfigDict(extra="forbid")

    split: str | None = Field(None, max_length=50, description="Hold out the answered rows of this split")
    fraction: float | None = Field(
        None, gt=0, le=0.9, allow_inf_nan=False, description="Hold out this fraction of the answered rows"
    )
    seed: int = Field(0, ge=0, le=2**31 - 1, description="Draws the fraction: the same seed holds out the same rows")
    same_as: uuid.UUID | None = Field(
        None,
        description="Hold out the rows that this earlier training of the task held out, so that the two versions are "
        "scored on the same rows (refused if the dataset changed since)",
    )

    @field_validator("fraction")
    @classmethod
    def _one_way(cls, value: float | None, info: Any) -> float | None:
        if value is not None and info.data.get("split") is not None:
            raise ValueError("Hold out a split or a fraction, not both")
        return value

    @model_validator(mode="after")
    def _same_alone(self) -> "HoldoutIn":
        if self.same_as is not None and (self.split is not None or self.fraction is not None):
            raise ValueError("The same rows as an earlier training, or a split, or a fraction")
        return self

    def to_holdout(self) -> Holdout:
        return Holdout(self.split, self.fraction, self.seed, self.same_as)


class PlanOut(BaseModel):
    """What a training would learn from and hold out, counted before it starts. Never the answers themselves."""

    version: int | None
    train_rows: int
    held_out_rows: int
    labels: dict[str, int]
    too_few: list[str]
    holdout: dict[str, Any]
    problems: list[str]

    @classmethod
    def of(cls, plan: Plan) -> "PlanOut":
        return cls(
            version=plan.version,
            train_rows=plan.train_rows,
            held_out_rows=plan.held_out_rows,
            labels=plan.labels,
            too_few=plan.too_few,
            holdout=plan.holdout,
            problems=plan.problems,
        )


class TrainingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trainer: str = Field(max_length=300, pattern=r"^[^/]+/[^/]+$", description="`owner/name`")
    params: dict[str, Any] = Field(default_factory=dict, description="The hyperparameters, checked against its schema")
    holdout: HoldoutIn = Field(default_factory=HoldoutIn)
    model: str | None = Field(
        None,
        max_length=100,
        pattern=r"^[a-z0-9][a-z0-9._-]*$",
        description="The name of the model that gets the result, in your own namespace: it is made by the first "
        "training and a later one adds a version. Empty: the name of the dataset and of the task",
    )
    retrain_after: int | None = Field(
        None, ge=1, le=10_000_000, description="Propose a new training once this many rows were answered since"
    )


class HistoryPointOut(BaseModel):
    at: datetime
    step: str
    metrics: dict[str, float]


class TrainingOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    status: str
    trainer: str
    trainer_version: str
    params: dict[str, Any]
    holdout: dict[str, Any]
    # What was counted when it was launched.
    train_rows: int
    held_out_rows: int
    labels: dict[str, int]
    dataset_version: int | None
    # What the trainer says of how it goes. Declared by the trainer: the platform did not measure any of it.
    step: str
    declared_metrics: dict[str, float]
    # How far it says it is (0 to 1), and what it reported each time (declared too), to draw its curve.
    progress: float | None
    history: list["HistoryPointOut"]
    logs: list[str]
    error: str | None
    # The model (`owner/name`) that gets the result. Once the job is `done`: the number of the version it made and the
    # id of the evaluation that scores it (the platform computes it: none for a kind of task it cannot score yet).
    model: str
    version: int | None
    evaluation: uuid.UUID | None
    # What the trainer says of its run (`seconds`, `hardware`, `energy_kwh`): declared, the platform could not see it.
    declared: dict[str, Any]
    # Whether the trainer of a job that waits or goes on is there: false is shown on the job, which is not abandoned.
    trainer_online: bool | None
    retrain_after: int | None = Field(
        None, description="Set when it was launched: a new training is proposed after so many new answers"
    )
    new_answers: int | None = Field(
        None, description="With `retrain_after`, on a job that is done: the rows answered since it was counted"
    )
    started_by: str
    created_at: datetime
    started_at: datetime | None
    updated_at: datetime

    @classmethod
    def of(cls, job: Any, outcome: Outcome | None = None) -> "TrainingOut":
        plan = job.plan
        outcome = outcome or Outcome()
        return cls(
            id=job.id,
            task_id=job.task_id,
            status=job.status,
            trainer=job.trainer,
            trainer_version=job.trainer_version,
            params=job.params,
            holdout=job.holdout,
            train_rows=plan.get("train_rows", 0),
            held_out_rows=plan.get("held_out_rows", 0),
            labels=plan.get("labels", {}),
            dataset_version=plan.get("version"),
            step=job.step,
            declared_metrics=job.metrics,
            logs=job.logs,
            error=job.error,
            model=job.model,
            version=outcome.version,
            evaluation=outcome.evaluation,
            trainer_online=outcome.trainer_online,
            retrain_after=job.retrain_after,
            new_answers=outcome.new_answers,
            progress=job.progress,
            history=[HistoryPointOut(**point) for point in job.history],
            declared=job.result,
            started_by=job.started_by_username,
            created_at=job.created_at,
            started_at=job.started_at,
            updated_at=job.updated_at,
        )


class HeartbeatOut(TrainerOut):
    # The trainings a person stopped: stop them cleanly.
    stop: list[uuid.UUID]

    @classmethod
    def with_beat(cls, base: TrainerOut, beat: Beat) -> "HeartbeatOut":
        return cls(**base.model_dump(), stop=beat.stop)


class TrainingTaskOut(BaseModel):
    id: uuid.UUID
    type: str
    name: str
    config: dict[str, Any]


class DataFileOut(BaseModel):
    """A file of data for this lease only: an address of the storage that stops working a little after it ends."""

    url: str
    rows: int
    format: str


class TrainingClaimOut(BaseModel):
    """A job for a trainer. Without work, `lease` is null."""

    lease: uuid.UUID | None = None
    expires_at: datetime | None = None
    job: uuid.UUID | None = None
    task: TrainingTaskOut | None = None
    labels: list[LabelOut] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    train_rows: int = 0
    held_out_rows: int = 0
    dataset_version: int | None = None
    # `train`: one line for each row, with its input and its `answer`. `held_out`: the inputs of the rows kept back to
    # be scored, with no answer: predict them and send what you predict.
    data: dict[str, DataFileOut] = Field(default_factory=dict)

    @classmethod
    def of(cls, claim: Claim | None) -> "TrainingClaimOut":
        if claim is None:
            return cls()
        job = claim.job
        return cls(
            lease=claim.lease,
            expires_at=claim.expires_at,
            job=job.id,
            task=TrainingTaskOut(
                id=claim.task.id, type=claim.task.type, name=claim.task.name, config=claim.task.config
            ),
            labels=[LabelOut.of(label) for label in claim.labels],
            params=job.params,
            train_rows=job.plan.get("train_rows", 0),
            held_out_rows=job.plan.get("held_out_rows", 0),
            dataset_version=job.plan.get("version"),
            data={part: DataFileOut(url=d.url, rows=d.rows, format=d.format) for part, d in claim.data.items()},
        )


class TrainingProgressIn(BaseModel):
    """How it goes, as the trainer says it: it is shown as declared by the trainer."""

    model_config = ConfigDict(extra="forbid")

    lease: uuid.UUID
    step: str | None = Field(None, max_length=200, description="`epoch 2/5`, `rows seen: 1200`")
    progress: float | None = Field(
        None, ge=0, le=1, allow_inf_nan=False, description="How far it is, from 0 to 1: the time left is told from it"
    )
    metrics: dict[Annotated[str, Field(max_length=100)], float] = Field(
        default_factory=dict, max_length=settings.TRAINING_MAX_METRICS, description="`loss`, a validation score…"
    )
    log: list[Annotated[str, Field(max_length=settings.TRAINING_MAX_LOG_LINE)]] = Field(
        default_factory=list, max_length=settings.TRAINING_MAX_LOG_LINES
    )

    @field_validator("metrics")
    @classmethod
    def _finite(cls, value: dict[str, float]) -> dict[str, float]:
        if any(not math.isfinite(v) for v in value.values()):
            raise ValueError("A metric is a finite number")
        return value


class TrainingProgressOut(BaseModel):
    # True when a person stopped the job: stop cleanly. The lease is released.
    stop: bool


class TrainingFailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lease: uuid.UUID
    reason: str = Field(max_length=500)


class TrainingResultFilesIn(BaseModel):
    """The files of the model the training made, announced before they are sent (the same as for any version)."""

    model_config = ConfigDict(extra="forbid")

    lease: uuid.UUID
    files: list[UploadFileIn] = Field(min_length=1)
    message: str = Field("", max_length=500)
    code: CodeIn | None = Field(
        None, description="A link to the code that trained it, if the trainer wants to give one"
    )


class TrainingResultPartsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lease: uuid.UUID
    file_id: uuid.UUID
    numbers: list[int] = Field(min_length=1, max_length=100, description="The numbers of the parts, from 1")


class TrainingPredictionIn(BaseModel):
    """What the trainer predicts for one of the rows held out: its `key` (as the held-out file gives it) and the label
    (a name of the task) or the number."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(max_length=200)
    prediction: str | Annotated[float, Field(strict=True, allow_inf_nan=False)]


class TrainingResultIn(BaseModel):
    """The end of the job: the predictions on the rows held out (the platform scores them, the trainer sends no score)
    and what it says of its run. The files must all have been sent."""

    model_config = ConfigDict(extra="forbid")

    lease: uuid.UUID
    predictions: list[TrainingPredictionIn] = Field(default_factory=list)
    seconds: float | None = Field(None, ge=0, le=10_000_000, allow_inf_nan=False, description="How long it trained")
    hardware: HardwareIn | None = Field(None, description="What it ran on: what it says, not checked")
    energy_kwh: float | None = Field(
        None, ge=0, le=1e9, allow_inf_nan=False, description="What it measured (CodeCarbon...): declared too"
    )


class TrainingResultOut(BaseModel):
    model: str
    version: int
    # The evaluation that scores the version: the platform computes it from the predictions. None when it does not
    # score this kind of task yet.
    evaluation: uuid.UUID | None
