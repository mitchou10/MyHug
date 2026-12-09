"""the runtimes of a model, and what a version stands on

Revision ID: a7d3e1f90c52
Revises: f6c92d58b1e3
Create Date: 2026-12-09 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7d3e1f90c52"
down_revision: str | None = "f6c92d58b1e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_runtimes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("owner", sa.String(length=255), nullable=False),
        sa.Column(
            "versions", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "hardware", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("max_calls", sa.Integer(), server_default="1", nullable=False),
        sa.Column("max_input_bytes", sa.Integer(), nullable=True),
        sa.Column("code_version", sa.String(length=100), server_default="", nullable=False),
        sa.Column("training_job_id", sa.Uuid(), nullable=True),
        sa.Column("registered_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("max_calls >= 1", name=op.f("ck_model_runtimes_max_calls")),
        sa.CheckConstraint(
            "max_input_bytes IS NULL OR max_input_bytes >= 1", name=op.f("ck_model_runtimes_max_input_bytes")
        ),
        sa.CheckConstraint("jsonb_typeof(versions) = 'array'", name=op.f("ck_model_runtimes_versions_shape")),
        sa.ForeignKeyConstraint(
            ["model_id"], ["models.id"], name=op.f("fk_model_runtimes_model_id_models"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["training_job_id"],
            ["training_jobs.id"],
            name=op.f("fk_model_runtimes_training_job_id_training_jobs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_runtimes")),
        sa.UniqueConstraint("model_id", "name", name="uq_model_runtimes_name"),
    )
    op.create_index(op.f("ix_model_runtimes_model_id"), "model_runtimes", ["model_id"])
    op.create_index("ix_model_runtimes_owner_id", "model_runtimes", ["owner_id"])
    op.add_column(
        "model_versions", sa.Column("stands_on", sa.String(length=10), server_default="weights", nullable=False)
    )
    # A version with no file but a code reference stands on its code.
    op.execute(
        "UPDATE model_versions SET stands_on = 'code' WHERE code_url IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM model_files f WHERE f.version_id = model_versions.id)"
    )
    op.create_check_constraint(
        op.f("ck_model_versions_stands_on"), "model_versions", "stands_on IN ('weights', 'code', 'endpoint', 'served')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_model_versions_stands_on"), "model_versions", type_="check")
    op.drop_column("model_versions", "stands_on")
    op.drop_index("ix_model_runtimes_owner_id", table_name="model_runtimes")
    op.drop_index(op.f("ix_model_runtimes_model_id"), table_name="model_runtimes")
    op.drop_table("model_runtimes")
