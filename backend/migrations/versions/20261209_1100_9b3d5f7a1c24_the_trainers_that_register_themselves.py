"""the trainers that register themselves

Revision ID: 9b3d5f7a1c24
Revises: 7d2f4a6b8c10
Create Date: 2026-12-09 11:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "9b3d5f7a1c24"
down_revision: str | None = "7d2f4a6b8c10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    jsonb = postgresql.JSONB(astext_type=sa.Text())
    op.create_table(
        "trainers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("owner", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("version", sa.String(length=100), server_default="", nullable=False),
        sa.Column("description", sa.String(length=1000), server_default="", nullable=False),
        sa.Column("task_types", jsonb, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("modalities", jsonb, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("languages", jsonb, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("hardware", jsonb, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("max_jobs", sa.Integer(), server_default="1", nullable=False),
        sa.Column("max_rows", sa.Integer(), nullable=True),
        sa.Column("params", jsonb, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("shared", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("max_jobs >= 1", name=op.f("ck_trainers_max_jobs")),
        sa.CheckConstraint("max_rows IS NULL OR max_rows >= 1", name=op.f("ck_trainers_max_rows")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trainers")),
        sa.UniqueConstraint("owner", "name", name="uq_trainers_name"),
    )
    op.create_index(op.f("ix_trainers_owner_id"), "trainers", ["owner_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_trainers_owner_id"), table_name="trainers")
    op.drop_table("trainers")
