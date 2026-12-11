"""a version of a model says which annotation it was trained on

Revision ID: e7b3c8d50a62
Revises: d6a2b7c49f51
Create Date: 2026-12-11 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7b3c8d50a62"
down_revision: str | None = "d6a2b7c49f51"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_version_datasets", sa.Column("annotation_id", sa.Uuid(), nullable=True))
    op.add_column("model_version_datasets", sa.Column("annotation", sa.String(length=100), nullable=True))
    op.create_foreign_key(
        op.f("fk_model_version_datasets_annotation_id_annotation_tasks"),
        "model_version_datasets",
        "annotation_tasks",
        ["annotation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_model_version_datasets_annotation_id"), "model_version_datasets", ["annotation_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_model_version_datasets_annotation_id"), table_name="model_version_datasets")
    op.drop_constraint(
        op.f("fk_model_version_datasets_annotation_id_annotation_tasks"), "model_version_datasets", type_="foreignkey"
    )
    op.drop_column("model_version_datasets", "annotation")
    op.drop_column("model_version_datasets", "annotation_id")
