"""add the schema of a table and the values of a regression

Revision ID: 8527d6c4163d
Revises: 0adca6b08bc8
Create Date: 2026-12-07 18:04:23.128689
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "8527d6c4163d"
down_revision: str | None = "0adca6b08bc8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dataset_columns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("dtype", sa.String(length=30), nullable=False),
        sa.Column("value_type", sa.String(length=10), server_default="text", nullable=False),
        sa.Column(
            "formats", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("role", sa.String(length=50), nullable=True),
        sa.Column("is_row_key", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(
            "value_type IN ('text', 'date', 'number', 'identifier', 'amount')",
            name=op.f("ck_dataset_columns_value_type"),
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["dataset_versions.id"],
            name=op.f("fk_dataset_columns_version_id_dataset_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_columns")),
        sa.UniqueConstraint("version_id", "name", name="uq_dataset_columns_name"),
        sa.UniqueConstraint("version_id", "position", name="uq_dataset_columns_position"),
    )
    op.create_index(
        "uq_dataset_columns_key", "dataset_columns", ["version_id"], unique=True, postgresql_where=sa.text("is_row_key")
    )
    op.add_column("annotations", sa.Column("value", sa.Numeric(precision=20, scale=6), nullable=True))
    op.add_column("annotations", sa.Column("row_key", sa.Text(), nullable=True))
    op.add_column(
        "dataset_versions",
        sa.Column(
            "null_tokens",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text('\'["", "null", "NaN", "n/a"]\'::jsonb'),
            nullable=False,
        ),
    )
    # The versions that exist already: their columns, as the worker found them.
    op.execute(
        """
        INSERT INTO dataset_columns (id, version_id, position, name, dtype)
        SELECT gen_random_uuid(), v.id, c.position - 1, c.item ->> 'name', COALESCE(c.item ->> 'dtype', 'string')
        FROM dataset_versions v
        CROSS JOIN LATERAL jsonb_array_elements(v.columns) WITH ORDINALITY AS c(item, position)
        """
    )


def downgrade() -> None:
    op.drop_column("dataset_versions", "null_tokens")
    op.drop_column("annotations", "row_key")
    op.drop_column("annotations", "value")
    op.drop_index("uq_dataset_columns_key", table_name="dataset_columns", postgresql_where=sa.text("is_row_key"))
    op.drop_table("dataset_columns")
