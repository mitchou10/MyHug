"""add the shapes and the points of the images

Revision ID: 43f36d5d9fdb
Revises: d11a19282394
Create Date: 2026-12-07 22:24:45.552588
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "43f36d5d9fdb"
down_revision: str | None = "d11a19282394"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "image_keypoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("instance", sa.Integer(), nullable=False),
        sa.Column("label_id", sa.Uuid(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("occluded", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_image_keypoints_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"], ["annotation_labels.id"], name=op.f("fk_image_keypoints_label_id_annotation_labels")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_image_keypoints")),
        sa.UniqueConstraint("annotation_id", "instance", "label_id", name="uq_image_keypoints_point"),
    )
    op.create_index(op.f("ix_image_keypoints_annotation_id"), "image_keypoints", ["annotation_id"], unique=False)
    op.create_table(
        "image_objects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("annotation_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("label_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("points", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.CheckConstraint("kind in ('polygon', 'polyline')", name=op.f("ck_image_objects_kind")),
        sa.ForeignKeyConstraint(
            ["annotation_id"],
            ["annotations.id"],
            name=op.f("fk_image_objects_annotation_id_annotations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"], ["annotation_labels.id"], name=op.f("fk_image_objects_label_id_annotation_labels")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_image_objects")),
        sa.UniqueConstraint("annotation_id", "position", name="uq_image_objects_position"),
    )
    op.create_index(op.f("ix_image_objects_annotation_id"), "image_objects", ["annotation_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_image_objects_annotation_id"), table_name="image_objects")
    op.drop_table("image_objects")
    op.drop_index(op.f("ix_image_keypoints_annotation_id"), table_name="image_keypoints")
    op.drop_table("image_keypoints")
