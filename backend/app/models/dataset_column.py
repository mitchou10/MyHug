import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.annotation import VALUE_TYPES
from app.models.base import Base


class DatasetColumn(Base):
    """What a column of a tabular version is, and what it should hold: the schema of reference of the dataset.

    `dtype` is read from the files by the worker. The rest (`value_type`, `formats`, `unit`, `description`, `role`, the
    key of the rows) is empty until someone who can edit the dataset says it: it tells the annotators what to expect
    and what a corrected value looks like."""

    __tablename__ = "dataset_columns"
    __table_args__ = (
        UniqueConstraint("version_id", "name", name="uq_dataset_columns_name"),
        UniqueConstraint("version_id", "position", name="uq_dataset_columns_position"),
        CheckConstraint(f"value_type IN ({', '.join(repr(v) for v in VALUE_TYPES)})", name="value_type"),
        # At most one column is the key of the rows of a version.
        Index("uq_dataset_columns_key", "version_id", unique=True, postgresql_where=text("is_row_key")),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(255))
    # The physical type found in the files: string, int, float, bool...
    dtype: Mapped[str] = mapped_column(String(30))
    value_type: Mapped[str] = mapped_column(String(10), default="text", server_default="text")
    formats: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    unit: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    role: Mapped[str | None] = mapped_column(String(50))
    is_row_key: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
