"""add the cells and the columns that annotators describe

Revision ID: 96e3c3a3439c
Revises: 8527d6c4163d
Create Date: 2026-12-07 19:24:57.898179
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "96e3c3a3439c"
down_revision: str | None = "8527d6c4163d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "column_annotations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("annotator", sa.String(length=255), nullable=False),
        sa.Column("annotator_username", sa.String(length=255), nullable=False),
        sa.Column("column_name", sa.String(length=255), nullable=False),
        sa.Column("role_label_id", sa.Uuid(), nullable=True),
        sa.Column("value_type", sa.String(length=10), server_default="text", nullable=False),
        sa.Column(
            "formats", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "value_type IN ('text', 'date', 'number', 'identifier', 'amount')",
            name=op.f("ck_column_annotations_value_type"),
        ),
        sa.ForeignKeyConstraint(
            ["role_label_id"],
            ["annotation_labels.id"],
            name=op.f("fk_column_annotations_role_label_id_annotation_labels"),
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["annotation_tasks.id"],
            name=op.f("fk_column_annotations_task_id_annotation_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_column_annotations")),
        sa.UniqueConstraint("task_id", "annotator", "column_name", name="uq_column_annotations_column"),
    )
    op.create_index(op.f("ix_column_annotations_task_id"), "column_annotations", ["task_id"], unique=False)
    op.create_table(
        "annotation_cells",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("column_name", sa.String(length=255), nullable=False),
        sa.Column("column_position", sa.Integer(), nullable=False),
        sa.Column("issue_label_id", sa.Uuid(), nullable=False),
        sa.Column("original_value", sa.Text(), nullable=True),
        sa.Column("corrected_value", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_annotation_cells_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["issue_label_id"],
            ["annotation_labels.id"],
            name=op.f("fk_annotation_cells_issue_label_id_annotation_labels"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annotation_cells")),
        sa.UniqueConstraint("annotation_id", "column_name", name="uq_annotation_cells_column"),
    )
    op.create_index(op.f("ix_annotation_cells_annotation_id"), "annotation_cells", ["annotation_id"], unique=False)
    op.create_index(
        "ix_annotation_cells_column_name_issue_label_id",
        "annotation_cells",
        ["column_name", "issue_label_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_annotation_cells_column_name_issue_label_id", table_name="annotation_cells")
    op.drop_index(op.f("ix_annotation_cells_annotation_id"), table_name="annotation_cells")
    op.drop_table("annotation_cells")
    op.drop_index(op.f("ix_column_annotations_task_id"), table_name="column_annotations")
    op.drop_table("column_annotations")
