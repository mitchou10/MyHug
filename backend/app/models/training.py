import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Integer, String, UniqueConstraint, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Trainer(Base):
    """A program that trains models (a script, a worker, a job on a GPU machine or a cluster) and **registered
    itself**: who it is, and what it can train. It is known by its owner and its name, like a preannotator, and it
    follows the same rule: whether it is there is not stored, it is worked out from the last sign of life
    (`last_seen_at`). A program that does both registers once in each list, under the same name."""

    __tablename__ = "trainers"
    __table_args__ = (
        UniqueConstraint("owner", "name", name="uq_trainers_name"),
        CheckConstraint("max_jobs >= 1", name="max_jobs"),
        CheckConstraint("max_rows IS NULL OR max_rows >= 1", name="max_rows"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Whose it is: the sub of the identity provider and the username (lower case), which is in its address.
    owner_id: Mapped[str] = mapped_column(String(255), index=True)
    owner: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[str] = mapped_column(String(100), default="", server_default="")
    description: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    # What it can train: the kinds of task, the kinds of data (empty: any), the languages it says it handles (empty:
    # not said).
    task_types: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    modalities: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    languages: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # What it runs on, as it says: the platform cannot check it. `kind` is `cpu` or `gpu`; the sizes are optional.
    hardware: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    # How many jobs it takes at once, and the largest dataset it takes, in rows (null: not said).
    max_jobs: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    max_rows: Mapped[int | None] = mapped_column(Integer)
    # The hyperparameters it accepts: the same small schema as the parameters of a preannotator.
    params: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # Private to its owner, or usable by the people who can edit the dataset it is asked to train on.
    shared: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Set when it says it leaves: it is offline until it registers again.
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
