from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.trainer import TrainerHardwareIn, TrainerHardwareOut
from app.services.model_runtimes import MAX_CALLS, MAX_INPUT_BYTES, MAX_VERSIONS, RuntimeInput, RuntimeView
from app.services.trainers import HardwareInput

Served = Annotated[int, Field(ge=1)] | Literal["latest"]


def _latest() -> list[int | Literal["latest"]]:
    return ["latest"]


class RuntimeIn(BaseModel):
    """What a runtime says of itself when it registers: the versions it serves and what it runs on."""

    model_config = ConfigDict(extra="forbid")

    versions: list[Served] = Field(
        default_factory=_latest,
        min_length=1,
        max_length=MAX_VERSIONS,
        description="The versions it serves: numbers of this model, or `latest`. Each must exist",
    )
    hardware: TrainerHardwareIn = Field(default_factory=TrainerHardwareIn)
    max_calls: int = Field(1, ge=1, le=MAX_CALLS, description="The most calls it takes at once")
    max_input_bytes: int | None = Field(None, ge=1, le=MAX_INPUT_BYTES, description="The largest input it takes")
    code_version: Annotated[str, StringConstraints(max_length=100)] = Field(
        "", description="The version of its own code (not of the model)"
    )

    def to_input(self) -> RuntimeInput:
        return RuntimeInput(
            versions=list(self.versions),
            hardware=HardwareInput(**self.hardware.model_dump()),
            max_calls=self.max_calls,
            max_input_bytes=self.max_input_bytes,
            code_version=self.code_version,
        )


class RuntimeOut(BaseModel):
    name: str
    owner: str
    # What it asked for (`latest` stays `latest`) and the numbers it serves now.
    versions: list[int | str]
    serves: list[int]
    # Worked out from the last sign of life: there, and not left.
    online: bool
    left: bool
    registered_at: datetime
    last_seen_at: datetime
    # For the people who can edit the model only.
    hardware: TrainerHardwareOut | None = None
    max_calls: int | None = None
    max_input_bytes: int | None = None
    code_version: str | None = None
    # How many calls it has taken: for the people who can edit the model.
    calls: int | None = None

    @classmethod
    def of(cls, view: RuntimeView) -> "RuntimeOut":
        r = view.runtime
        out = cls(
            name=r.name,
            owner=r.owner,
            versions=list(r.versions),
            serves=view.serves,
            online=view.online,
            left=r.left_at is not None,
            registered_at=r.registered_at,
            last_seen_at=r.last_seen_at,
        )
        if view.detail:
            out.hardware = TrainerHardwareOut(**r.hardware)
            out.max_calls, out.max_input_bytes, out.code_version = r.max_calls, r.max_input_bytes, r.code_version
            out.calls = view.calls
        return out
