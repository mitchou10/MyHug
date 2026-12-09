"""the calls to a model

Revision ID: b8e4f2a61d73
Revises: a7d3e1f90c52
Create Date: 2026-12-09 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b8e4f2a61d73"
down_revision: str | None = "a7d3e1f90c52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("requested_by", sa.String(length=255), nullable=False),
        sa.Column("requested_by_username", sa.String(length=255), nullable=False),
        sa.Column("input", postgresql.JSONB(astext_type=sa.Text(), none_as_null=True), nullable=True),
        sa.Column(
            "params", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("input_bytes", sa.Integer(), server_default="0", nullable=False),
        sa.Column("output", postgresql.JSONB(astext_type=sa.Text(), none_as_null=True), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="queued", nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("runtime_id", sa.Uuid(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tries", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("took_ms", sa.Integer(), nullable=True),
        sa.Column("ran_ms", sa.Integer(), nullable=True),
        sa.CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name=op.f("ck_model_calls_status")),
        sa.CheckConstraint("tries >= 0", name=op.f("ck_model_calls_tries")),
        sa.ForeignKeyConstraint(
            ["model_id"], ["models.id"], name=op.f("fk_model_calls_model_id_models"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["runtime_id"],
            ["model_runtimes.id"],
            name=op.f("fk_model_calls_runtime_id_model_runtimes"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_calls")),
    )
    op.create_index("ix_model_calls_waiting", "model_calls", ["model_id", "status", "created_at"])
    op.create_index("ix_model_calls_requested_by", "model_calls", ["requested_by", "created_at"])
    op.create_index("ix_model_calls_runtime_id", "model_calls", ["runtime_id"])


def downgrade() -> None:
    op.drop_index("ix_model_calls_runtime_id", table_name="model_calls")
    op.drop_index("ix_model_calls_requested_by", table_name="model_calls")
    op.drop_index("ix_model_calls_waiting", table_name="model_calls")
    op.drop_table("model_calls")
