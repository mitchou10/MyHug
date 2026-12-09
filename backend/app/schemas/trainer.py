from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.config import settings
from app.models.dataset import MODALITIES
from app.schemas.preannotator import ParamIn, ParamOut
from app.services.registry import ParamInput
from app.services.trainers import MAX_ROWS, HardwareInput, TrainerInput, TrainerView

Modality = Literal[MODALITIES]  # ty: ignore[invalid-type-form]


class TrainerHardwareIn(BaseModel):
    """What a trainer runs on, as it says: the platform cannot check it."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["cpu", "gpu"] = "cpu"
    memory_gb: float | None = Field(None, gt=0, le=1_000_000, allow_inf_nan=False, description="Memory of the machine")
    gpus: int = Field(0, ge=0, le=1024, description="How many cards")
    gpu_memory_gb: float | None = Field(
        None, gt=0, le=1_000_000, allow_inf_nan=False, description="Memory of each card"
    )

    @model_validator(mode="after")
    def _consistent(self) -> "TrainerHardwareIn":
        if self.kind == "cpu" and (self.gpus or self.gpu_memory_gb is not None):
            raise ValueError("A trainer on cpu has no card: say gpu")
        if self.kind == "gpu" and self.gpus < 1:
            raise ValueError("A trainer on gpu has at least one card")
        return self


class TrainerHardwareOut(BaseModel):
    kind: str
    memory_gb: float | None
    gpus: int
    gpu_memory_gb: float | None


class TrainerIn(BaseModel):
    """What a trainer says of itself when it registers."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field("", max_length=100)
    description: str = Field("", max_length=1000)
    task_types: list[str] = Field(
        min_length=1, max_length=40, description="The kinds of task it trains, as the tasks name them (`ner`, …)"
    )
    modalities: list[Modality] = Field(
        default_factory=list, description="The kinds of data it reads. Empty: any of the ones its tasks read"
    )
    languages: list[Annotated[str, Field(max_length=20)]] = Field(default_factory=list, max_length=50)
    hardware: TrainerHardwareIn = Field(default_factory=TrainerHardwareIn)
    max_jobs: int = Field(1, ge=1, le=settings.TRAINER_MAX_JOBS, description="The most jobs it takes at once")
    max_rows: int | None = Field(None, ge=1, le=MAX_ROWS, description="The largest dataset it takes, in rows")
    params: list[ParamIn] = Field(
        default_factory=list, max_length=50, description="The hyperparameters a person may set when it trains"
    )
    shared: bool = Field(
        False,
        description="Usable by the people who can edit the dataset it is asked to train on, not only by its owner",
    )

    def to_input(self) -> TrainerInput:
        return TrainerInput(
            version=self.version,
            description=self.description,
            task_types=self.task_types,
            modalities=list(self.modalities),
            languages=self.languages,
            hardware=HardwareInput(**self.hardware.model_dump()),
            max_jobs=self.max_jobs,
            max_rows=self.max_rows,
            params=[ParamInput(p.name, p.type, p.default, p.min, p.max, p.choices, p.description) for p in self.params],
            shared=self.shared,
        )


class TrainerOut(BaseModel):
    owner: str
    name: str
    version: str
    description: str
    task_types: list[str]
    modalities: list[str]
    languages: list[str]
    hardware: TrainerHardwareOut
    max_jobs: int
    max_rows: int | None
    params: list[ParamOut]
    shared: bool
    # Worked out from the last sign of life: there, and not left.
    online: bool
    left: bool
    registered_at: datetime
    last_seen_at: datetime

    @classmethod
    def of(cls, view: TrainerView) -> "TrainerOut":
        t = view.trainer
        return cls(
            owner=t.owner,
            name=t.name,
            version=t.version,
            description=t.description,
            task_types=list(t.task_types),
            modalities=list(t.modalities),
            languages=list(t.languages),
            hardware=TrainerHardwareOut(**t.hardware),
            max_jobs=t.max_jobs,
            max_rows=t.max_rows,
            params=[ParamOut(**item) for item in t.params],
            shared=t.shared,
            online=view.online,
            left=t.left_at is not None,
            registered_at=t.registered_at,
            last_seen_at=t.last_seen_at,
        )
