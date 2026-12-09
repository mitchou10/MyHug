import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
CALL_STATUSES = (QUEUED, RUNNING, DONE, FAILED)


class ModelCall(Base):
    """A call to a model: an input that waits in a queue until a runtime takes it under a **lease**, and the answer. The
    platform runs no inference: it only passes the call and the answer.

    The input and the output are kept only as long as the result is (then they are emptied: the row stays, with who
    asked, when, how long it took); they are never written to a log. The times are the platform's: what a runtime says
    of itself is declared, as everywhere else."""

    __tablename__ = "model_calls"
    __table_args__ = (
        CheckConstraint(f"status IN ({', '.join(repr(s) for s in CALL_STATUSES)})", name="status"),
        CheckConstraint("tries >= 0", name="tries"),
        # The runtimes look for the oldest call that waits for a version of a model.
        Index("ix_model_calls_waiting", "model_id", "status", "created_at"),
        Index("ix_model_calls_requested_by", "requested_by", "created_at"),
        Index("ix_model_calls_runtime_id", "runtime_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    # The version that was asked for, worked out when the call was made (an alias or `latest` is a number here), so
    # that an answer says which version gave it. The number stays if the version is deleted.
    version_number: Mapped[int] = mapped_column(Integer)
    requested_by: Mapped[str] = mapped_column(String(255))
    requested_by_username: Mapped[str] = mapped_column(String(255))
    input: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    input_bytes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    output: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    status: Mapped[str] = mapped_column(String(10), default=QUEUED, server_default=QUEUED)
    error: Mapped[str | None] = mapped_column(String(500))
    # The runtime that has it (or had it), and the time it has to answer: its heartbeats renew it.
    runtime_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("model_runtimes.id", ondelete="SET NULL"))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tries: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the platform measured: from the call to the answer, and from the last time a runtime took it to the answer.
    took_ms: Mapped[int | None] = mapped_column(Integer)
    ran_ms: Mapped[int | None] = mapped_column(Integer)
