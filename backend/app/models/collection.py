import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

PUBLIC, PRIVATE = "public", "private"
VISIBILITIES = (PUBLIC, PRIVATE)
DATASET, MODEL = "dataset", "model"
ITEM_TYPES = (DATASET, MODEL)


class Collection(Base):
    """A selection of datasets and models, found at `/collections/{owner}/{slug}`: references and the reasons they are
    together, never copies. A private collection is seen by its owner only, and changed by nobody else."""

    __tablename__ = "collections"
    __table_args__ = (
        UniqueConstraint("owner", "slug", name="uq_collections_owner_slug"),
        CheckConstraint(f"visibility IN ({', '.join(repr(v) for v in VISIBILITIES)})", name="visibility"),
        CheckConstraint("likes_count >= 0", name="likes_count"),
        Index("ix_collections_updated_at", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # The namespace: the name of the person who made it. Never changes, and neither does the slug.
    owner: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    visibility: Mapped[str] = mapped_column(String(10), default=PUBLIC, server_default=PUBLIC)
    # Counted when it happens, so a list does not count them again for every line.
    likes_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The `sub` claim of the identity provider, and the name the owner had then (there is no users table).
    created_by: Mapped[str] = mapped_column(String(255), index=True)
    created_by_username: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CollectionItem(Base):
    """A dataset or a model in a collection, as `owner/name`, with why it is there. A reference, never a copy: it is not
    a foreign key, so an item that becomes private or is deleted stays in the list (the page shows it as missing)."""

    __tablename__ = "collection_items"
    __table_args__ = (
        CheckConstraint(f"type IN ({', '.join(repr(t) for t in ITEM_TYPES)})", name="type"),
        CheckConstraint("position >= 0", name="position"),
        Index("ix_collection_items_collection_id_position", "collection_id", "position"),
    )

    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True)
    type: Mapped[str] = mapped_column(String(10), primary_key=True)
    # `owner/name`, in lower case.
    ref: Mapped[str] = mapped_column(String(201), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CollectionLike(Base):
    """Somebody likes a collection. One per person: liking twice changes nothing."""

    __tablename__ = "collection_likes"
    __table_args__ = (Index("ix_collection_likes_user_id", "user_id"),)

    collection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
