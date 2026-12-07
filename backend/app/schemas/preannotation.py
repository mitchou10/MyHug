import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.annotation import ProposalPayload
from app.services.annotations import AnswerBody
from app.services.preannotations import MAX_BATCH, BatchResult, ModelStats, ProposalItem, RunView, Stats

RunStatus = Literal["running", "stopped", "done"]


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1, max_length=255, description="The model that made the proposals")
    version: str = Field("", max_length=100, description="Its version: the statistics are told by version")
    expected: int | None = Field(None, ge=0, description="How many proposals are planned, to show how far it is")
    params: dict[str, Any] = Field(default_factory=dict, description="How the model was run: kept, never read")


class RunPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: RunStatus


class RunOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    status: Literal["running", "stopped", "done", "deleted"]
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

    @classmethod
    def of(cls, s: ModelStats) -> "ModelStatsOut":
        return cls(**s.__dict__)


class StatsOut(BaseModel):
    models: list[ModelStatsOut]
    mine_only: bool = Field(description="The numbers are only my own decisions: I do not edit the task")

    @classmethod
    def of(cls, stats: Stats) -> "StatsOut":
        return cls(models=[ModelStatsOut.of(m) for m in stats.models], mine_only=stats.mine_only)
