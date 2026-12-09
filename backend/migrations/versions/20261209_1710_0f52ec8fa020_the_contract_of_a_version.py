"""the contract of a version

Revision ID: 0f52ec8fa020
Revises: c3a95d7e1f40
Create Date: 2026-12-09 17:10:10.322731
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0f52ec8fa020"
down_revision: str | None = "c3a95d7e1f40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_uploads", sa.Column("label", sa.String(length=50), nullable=True))
    op.add_column(
        "model_uploads",
        sa.Column("contract", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "model_uploads",
        sa.Column("hyperparameters", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    )
    op.add_column("model_versions", sa.Column("label", sa.String(length=50), nullable=True))
    op.add_column(
        "model_versions",
        sa.Column("contract", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "model_versions",
        sa.Column("hyperparameters", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    )
    op.create_index(
        "uq_model_versions_label",
        "model_versions",
        ["model_id", "label"],
        unique=True,
        postgresql_where=sa.text("label IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_model_versions_label", table_name="model_versions", postgresql_where=sa.text("label IS NOT NULL"))
    op.drop_column("model_versions", "hyperparameters")
    op.drop_column("model_versions", "contract")
    op.drop_column("model_versions", "label")
    op.drop_column("model_uploads", "hyperparameters")
    op.drop_column("model_uploads", "contract")
    op.drop_column("model_uploads", "label")
