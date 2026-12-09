import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ModelRuntime(Base):
    """A program that **serves** a model and says, by itself, that it is there: which versions it serves, what it runs
    on, how many calls it takes at once. The same rule as the trainers and the preannotators: whether it is there is
    not stored, it is worked out from its last sign of life (`last_seen_at`). A model has several (a CPU one and a GPU
    one, two copies); it goes with its model, and it does not belong to a version: a new runtime may serve an old
    one."""

    __tablename__ = "model_runtimes"
    __table_args__ = (
        UniqueConstraint("model_id", "name", name="uq_model_runtimes_name"),
        CheckConstraint("max_calls >= 1", name="max_calls"),
        CheckConstraint("max_input_bytes IS NULL OR max_input_bytes >= 1", name="max_input_bytes"),
        CheckConstraint("jsonb_typeof(versions) = 'array'", name="versions_shape"),
        Index("ix_model_runtimes_owner_id", "owner_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    # Who registered it: the sub of the identity provider and the username.
    owner_id: Mapped[str] = mapped_column(String(255))
    owner: Mapped[str] = mapped_column(String(255))
    # The versions it serves: numbers, or `latest` (whatever is the highest number when it is asked).
    versions: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # What it runs on, as it says (the platform cannot check it): the same shape as the hardware of a trainer.
    hardware: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    max_calls: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    max_input_bytes: Mapped[int | None] = mapped_column(Integer)
    # The version of its own code (not of the model).
    code_version: Mapped[str] = mapped_column(String(100), default="", server_default="")
    # When a trainer serves what it made, the training whose program it is.
    training_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("training_jobs.id", ondelete="SET NULL"))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
