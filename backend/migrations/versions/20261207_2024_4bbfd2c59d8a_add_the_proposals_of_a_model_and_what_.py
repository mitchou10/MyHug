"""add the proposals of a model and what people decide of them

Revision ID: 4bbfd2c59d8a
Revises: 96e3c3a3439c
Create Date: 2026-12-07 20:24:00.103995
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4bbfd2c59d8a"
down_revision: str | None = "96e3c3a3439c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "proposal_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("annotator", sa.String(length=255), nullable=False),
        sa.Column("outcome", sa.String(length=10), nullable=False),
        sa.Column("model", sa.String(length=255), nullable=False),
        sa.Column("version", sa.String(length=100), server_default="", nullable=False),
        sa.Column("task_type", sa.String(length=30), nullable=False),
        sa.Column("modality", sa.String(length=20), nullable=False),
        sa.Column("language", sa.String(length=50), server_default="", nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("edit_score", sa.Float(), nullable=True),
        sa.Column("decision_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("outcome IN ('accepted', 'edited', 'rejected')", name=op.f("ck_proposal_decisions_outcome")),
        sa.CheckConstraint(
            "edit_score IS NULL OR (edit_score >= 0 AND edit_score <= 1)", name=op.f("ck_proposal_decisions_edit_score")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proposal_decisions")),
        sa.UniqueConstraint("proposal_id", "annotator", name="uq_proposal_decisions_annotator"),
    )
    op.create_index("ix_proposal_decisions_model", "proposal_decisions", ["model", "version"], unique=False)
    op.create_index("ix_proposal_decisions_task_id", "proposal_decisions", ["task_id"], unique=False)
    op.create_table(
        "preannotation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="running", nullable=False),
        sa.Column("model", sa.String(length=255), nullable=False),
        sa.Column("version", sa.String(length=100), server_default="", nullable=False),
        sa.Column("expected", sa.Integer(), nullable=True),
        sa.Column(
            "params", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("started_by", sa.String(length=255), nullable=False),
        sa.Column("started_by_username", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('running', 'stopped', 'done', 'deleted')", name=op.f("ck_preannotation_runs_status")
        ),
        sa.CheckConstraint("expected IS NULL OR expected >= 0", name=op.f("ck_preannotation_runs_expected")),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["annotation_tasks.id"],
            name=op.f("fk_preannotation_runs_task_id_annotation_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preannotation_runs")),
    )
    op.create_index(
        "ix_preannotation_runs_task_id_created_at", "preannotation_runs", ["task_id", "created_at"], unique=False
    )
    op.create_table(
        "proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("split", sa.String(length=50), nullable=False),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="active", nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('active', 'superseded')", name=op.f("ck_proposals_status")),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name=op.f("ck_proposals_confidence")
        ),
        sa.CheckConstraint("row_index >= 0", name=op.f("ck_proposals_row_index")),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["preannotation_runs.id"],
            name=op.f("fk_proposals_run_id_preannotation_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"], ["annotation_tasks.id"], name=op.f("fk_proposals_task_id_annotation_tasks"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proposals")),
        sa.UniqueConstraint("run_id", "split", "row_index", name="uq_proposals_run_row"),
    )
    op.create_index(op.f("ix_proposals_run_id"), "proposals", ["run_id"], unique=False)
    op.create_index(
        "uq_proposals_active_row",
        "proposals",
        ["task_id", "split", "row_index"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.add_column("annotations", sa.Column("origin", sa.String(length=20), server_default="human", nullable=False))
    op.create_check_constraint(
        op.f("ck_annotations_origin"), "annotations", "origin IN ('human', 'model_accepted', 'model_edited')"
    )
    op.add_column("annotations", sa.Column("proposal_id", sa.Uuid(), nullable=True))
    op.add_column("annotations", sa.Column("run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_annotations_proposal_id_proposals"),
        "annotations",
        "proposals",
        ["proposal_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_annotations_run_id_preannotation_runs"),
        "annotations",
        "preannotation_runs",
        ["run_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_annotations_run_id_preannotation_runs"), "annotations", type_="foreignkey")
    op.drop_constraint(op.f("fk_annotations_proposal_id_proposals"), "annotations", type_="foreignkey")
    op.drop_column("annotations", "run_id")
    op.drop_column("annotations", "proposal_id")
    op.drop_constraint(op.f("ck_annotations_origin"), "annotations", type_="check")
    op.drop_column("annotations", "origin")
    op.drop_index("uq_proposals_active_row", table_name="proposals", postgresql_where=sa.text("status = 'active'"))
    op.drop_index(op.f("ix_proposals_run_id"), table_name="proposals")
    op.drop_table("proposals")
    op.drop_index("ix_preannotation_runs_task_id_created_at", table_name="preannotation_runs")
    op.drop_table("preannotation_runs")
    op.drop_index("ix_proposal_decisions_task_id", table_name="proposal_decisions")
    op.drop_index("ix_proposal_decisions_model", table_name="proposal_decisions")
    op.drop_table("proposal_decisions")
