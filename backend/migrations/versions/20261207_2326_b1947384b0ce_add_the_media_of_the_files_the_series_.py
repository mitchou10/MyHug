"""add the media of the files, the series and the copies of media

Revision ID: b1947384b0ce
Revises: 43f36d5d9fdb
Create Date: 2026-12-07 23:26:14.829624
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b1947384b0ce"
down_revision: str | None = "43f36d5d9fdb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dataset_series",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=512), nullable=False),
        sa.Column("points", sa.BigInteger(), nullable=False),
        sa.Column("time_column", sa.String(length=1000), nullable=True),
        sa.Column("start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("freq", sa.String(length=50), nullable=True),
        sa.Column("value_columns", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.ForeignKeyConstraint(
            ["file_id"], ["dataset_files.id"], name=op.f("fk_dataset_series_file_id_dataset_files"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["dataset_versions.id"],
            name=op.f("fk_dataset_series_version_id_dataset_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_series")),
        sa.UniqueConstraint("file_id", name="uq_dataset_series_file"),
    )
    op.create_index(op.f("ix_dataset_series_version_id"), "dataset_series", ["version_id"], unique=False)
    op.add_column(
        "dataset_file_derivatives",
        sa.Column("info", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
    )
    op.add_column("dataset_files", sa.Column("duration_s", sa.Float(), nullable=True))
    op.add_column("dataset_files", sa.Column("sample_rate", sa.Integer(), nullable=True))
    op.add_column("dataset_files", sa.Column("channels", sa.Integer(), nullable=True))
    op.add_column("dataset_files", sa.Column("codec", sa.String(length=50), nullable=True))
    op.add_column("dataset_files", sa.Column("fps", sa.Float(), nullable=True))
    op.add_column("dataset_files", sa.Column("width", sa.Integer(), nullable=True))
    op.add_column("dataset_files", sa.Column("height", sa.Integer(), nullable=True))
    op.drop_constraint(op.f("ck_dataset_file_derivatives_kind"), "dataset_file_derivatives", type_="check")
    op.create_check_constraint(
        op.f("ck_dataset_file_derivatives_kind"),
        "dataset_file_derivatives",
        "kind IN ('parquet', 'peaks', 'proxy', 'summary')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM dataset_file_derivatives WHERE kind <> 'parquet'")
    op.drop_constraint(op.f("ck_dataset_file_derivatives_kind"), "dataset_file_derivatives", type_="check")
    op.create_check_constraint(
        op.f("ck_dataset_file_derivatives_kind"), "dataset_file_derivatives", "kind IN ('parquet')"
    )
    op.drop_column("dataset_files", "height")
    op.drop_column("dataset_files", "width")
    op.drop_column("dataset_files", "fps")
    op.drop_column("dataset_files", "codec")
    op.drop_column("dataset_files", "channels")
    op.drop_column("dataset_files", "sample_rate")
    op.drop_column("dataset_files", "duration_s")
    op.drop_column("dataset_file_derivatives", "info")
    op.drop_index(op.f("ix_dataset_series_version_id"), table_name="dataset_series")
    op.drop_table("dataset_series")
