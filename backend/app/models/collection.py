import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

PUBLIC, PRIVATE = "public", "private"
VISIBILITIES = (PUBLIC, PRIVATE)


class Collection(Base):
    """A selection of datasets and models, found at `/collections/{owner}/{slug}`: references and the reasons they are
    together, never copies. A private collection is seen by its owner only, and changed by nobody else."""

    __tablename__ = "collections"
    __table_args__ = (
        UniqueConstraint("owner", "slug", name="uq_collections_owner_slug"),
        CheckConstraint(f"visibility IN ({', '.join(repr(v) for v in VISIBILITIES)})", name="visibility"),
        Index("ix_collections_updated_at", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # The namespace: the name of the person who made it. Never changes, and neither does the slug.
    owner: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    visibility: Mapped[str] = mapped_column(String(10), default=PUBLIC, server_default=PUBLIC)
    # The `sub` claim of the identity provider, and the name the owner had then (there is no users table).
    created_by: Mapped[str] = mapped_column(String(255), index=True)
    created_by_username: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
