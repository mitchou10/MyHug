"""add the choices and the captions of the images

Revision ID: d11a19282394
Revises: 4bbfd2c59d8a
Create Date: 2026-12-07 21:24:15.544537
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d11a19282394"
down_revision: str | None = "4bbfd2c59d8a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "annotation_choices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("label_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_annotation_choices_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"], ["annotation_labels.id"], name=op.f("fk_annotation_choices_label_id_annotation_labels")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annotation_choices")),
        sa.UniqueConstraint("annotation_id", "label_id", name="uq_annotation_choices_label"),
    )
    op.create_index(op.f("ix_annotation_choices_annotation_id"), "annotation_choices", ["annotation_id"], unique=False)
    op.create_table(
        "image_captions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_image_captions_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_image_captions")),
        sa.UniqueConstraint("annotation_id", "position", name="uq_image_captions_position"),
    )
    op.create_index(op.f("ix_image_captions_annotation_id"), "image_captions", ["annotation_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_image_captions_annotation_id"), table_name="image_captions")
    op.drop_table("image_captions")
    op.drop_index(op.f("ix_annotation_choices_annotation_id"), table_name="annotation_choices")
    op.drop_table("annotation_choices")
