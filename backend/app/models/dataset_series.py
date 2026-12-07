import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DatasetSeries(Base):
    """A series of a dataset of time series: a file of the version, read as one series. The values stay in the file
    (never in the database); this is what is known without reading them, to draw a series and to annotate it."""

    __tablename__ = "dataset_series"
    __table_args__ = (UniqueConstraint("file_id", name="uq_dataset_series_file"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset_files.id", ondelete="CASCADE"))
    # The name shown: the path of the file without its suffix.
    key: Mapped[str] = mapped_column(String(512))
    points: Mapped[int] = mapped_column(BigInteger)
    # The column that holds the time, when the file has one; then the first and the last time, and the step between two
    # points as an ISO 8601 duration (`PT1H`) when it is always the same, None when it is not.
    time_column: Mapped[str | None] = mapped_column(String(1000))
    start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    freq: Mapped[str | None] = mapped_column(String(50))
    # The columns that hold numbers: what can be drawn and annotated.
    value_columns: Mapped[list[Any]] = mapped_column(JSONB, default=list, server_default="[]")
