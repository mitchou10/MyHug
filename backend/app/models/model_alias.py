import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# `latest` is the highest number and is kept by the platform: it is never a row, and nobody moves it by hand.
LATEST = "latest"
SET, REMOVED = "set", "removed"


class ModelAlias(Base):
    """A name that points to a version of a model (`production`): a client that calls it does not move when it does.

    It goes with its model and with the version it points to (a service refuses to delete a version that is pointed
    to, and says which alias does)."""

    __tablename__ = "model_aliases"
    __table_args__ = (
        UniqueConstraint("model_id", "name", name="uq_model_aliases_name"),
        Index("ix_model_aliases_version_id", "version_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(50))
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"))
    set_by: Mapped[str] = mapped_column(String(255))
    set_by_username: Mapped[str] = mapped_column(String(255))
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ModelAliasMove(Base):
    """One move of an alias: who, when, from which version to which. It stays when the version goes (the numbers are
    kept), so that a regression can be traced to a move."""

    __tablename__ = "model_alias_moves"
    __table_args__ = (
        CheckConstraint(f"action IN ('{SET}', '{REMOVED}')", name="action"),
        Index("ix_model_alias_moves_model_id_moved_at", "model_id", "moved_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    alias: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(10))
    from_version: Mapped[int | None] = mapped_column(Integer)
    to_version: Mapped[int | None] = mapped_column(Integer)
    moved_by: Mapped[str] = mapped_column(String(255))
    moved_by_username: Mapped[str] = mapped_column(String(255))
    moved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
