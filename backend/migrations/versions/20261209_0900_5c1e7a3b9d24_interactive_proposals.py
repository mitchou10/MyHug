"""the interactive proposals of the preannotators

Revision ID: 5c1e7a3b9d24
Revises: 2a449f1a8af0
Create Date: 2026-12-09 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "5c1e7a3b9d24"
down_revision: str | None = "2a449f1a8af0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "preannotators", sa.Column("interactive", sa.Boolean(), server_default=sa.text("false"), nullable=False)
    )
    op.create_table(
        "interactive_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("preannotator_id", sa.Uuid(), nullable=False),
        sa.Column("split", sa.String(length=50), nullable=False),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("requested_by", sa.String(length=255), nullable=False),
        sa.Column("prompt", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'taken', 'done', 'failed', 'expired')", name=op.f("ck_interactive_calls_status")
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["annotation_tasks.id"],
            name=op.f("fk_interactive_calls_task_id_annotation_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["preannotator_id"],
            ["preannotators.id"],
            name=op.f("fk_interactive_calls_preannotator_id_preannotators"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interactive_calls")),
    )
    op.create_index("ix_interactive_calls_waiting", "interactive_calls", ["preannotator_id", "status"])
    op.create_index("ix_interactive_calls_person", "interactive_calls", ["requested_by", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_interactive_calls_person", table_name="interactive_calls")
    op.drop_index("ix_interactive_calls_waiting", table_name="interactive_calls")
    op.drop_table("interactive_calls")
    op.drop_column("preannotators", "interactive")
