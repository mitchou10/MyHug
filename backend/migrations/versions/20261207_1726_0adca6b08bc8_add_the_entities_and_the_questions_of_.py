"""add the entities and the questions of annotation

Revision ID: 0adca6b08bc8
Revises: c20debae9102
Create Date: 2026-12-07 17:26:23.845803
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0adca6b08bc8"
down_revision: str | None = "c20debae9102"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "annotation_spans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("label_id", sa.Uuid(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint("start_char >= 0 AND end_char > start_char", name=op.f("ck_annotation_spans_offsets")),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_annotation_spans_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"], ["annotation_labels.id"], name=op.f("fk_annotation_spans_label_id_annotation_labels")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annotation_spans")),
        sa.UniqueConstraint("annotation_id", "start_char", "end_char", "label_id", name="uq_annotation_spans_passage"),
    )
    op.create_index(op.f("ix_annotation_spans_annotation_id"), "annotation_spans", ["annotation_id"], unique=False)
    op.create_table(
        "qa_pairs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("answer_start_char", sa.Integer(), nullable=True),
        sa.Column("answer_end_char", sa.Integer(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(answer_start_char IS NULL AND answer_end_char IS NULL) OR (answer_start_char >= 0 AND answer_end_char > answer_start_char)",
            name=op.f("ck_qa_pairs_answer_offsets"),
        ),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_qa_pairs_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qa_pairs")),
    )
    op.create_index(op.f("ix_qa_pairs_annotation_id"), "qa_pairs", ["annotation_id"], unique=False)
    op.create_table(
        "qa_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("pair_id", sa.Uuid(), nullable=False),
        sa.Column("start_char", sa.Integer(), nullable=False),
        sa.Column("end_char", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.CheckConstraint("start_char >= 0 AND end_char > start_char", name=op.f("ck_qa_sources_offsets")),
        sa.ForeignKeyConstraint(
            ["pair_id"], ["qa_pairs.id"], name=op.f("fk_qa_sources_pair_id_qa_pairs"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qa_sources")),
    )
    op.create_index(op.f("ix_qa_sources_pair_id"), "qa_sources", ["pair_id"], unique=False)
    op.add_column("annotation_labels", sa.Column("kind", sa.String(length=10), server_default="entity", nullable=False))
    op.add_column(
        "annotation_labels", sa.Column("value_type", sa.String(length=10), server_default="text", nullable=False)
    )
    op.add_column(
        "annotation_labels",
        sa.Column(
            "formats", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )
    op.add_column(
        "annotation_labels",
        sa.Column(
            "examples", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )
    op.create_check_constraint(op.f("ck_annotation_labels_kind"), "annotation_labels", "kind IN ('entity', 'semantic')")
    op.create_check_constraint(
        op.f("ck_annotation_labels_value_type"),
        "annotation_labels",
        "value_type IN ('text', 'date', 'number', 'identifier', 'amount')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_annotation_labels_value_type"), "annotation_labels", type_="check")
    op.drop_constraint(op.f("ck_annotation_labels_kind"), "annotation_labels", type_="check")
    op.drop_column("annotation_labels", "examples")
    op.drop_column("annotation_labels", "formats")
    op.drop_column("annotation_labels", "value_type")
    op.drop_column("annotation_labels", "kind")
    op.drop_index(op.f("ix_qa_sources_pair_id"), table_name="qa_sources")
    op.drop_table("qa_sources")
    op.drop_index(op.f("ix_qa_pairs_annotation_id"), table_name="qa_pairs")
    op.drop_table("qa_pairs")
    op.drop_index(op.f("ix_annotation_spans_annotation_id"), table_name="annotation_spans")
    op.drop_table("annotation_spans")
