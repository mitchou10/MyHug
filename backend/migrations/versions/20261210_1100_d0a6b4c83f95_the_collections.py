"""the collections

Revision ID: d0a6b4c83f95
Revises: c9f5a3b72e84
Create Date: 2026-12-10 11:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d0a6b4c83f95"
down_revision: str | None = "c9f5a3b72e84"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "collections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("visibility", sa.String(length=10), server_default="public", nullable=False),
        sa.Column("created_by", sa.String(length=255), nullable=False),
        sa.Column("created_by_username", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("visibility IN ('public', 'private')", name=op.f("ck_collections_visibility")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collections")),
        sa.UniqueConstraint("owner", "slug", name="uq_collections_owner_slug"),
    )
    op.create_index(op.f("ix_collections_created_by"), "collections", ["created_by"])
    op.create_index("ix_collections_updated_at", "collections", ["updated_at"])


def downgrade() -> None:
    op.drop_index("ix_collections_updated_at", table_name="collections")
    op.drop_index(op.f("ix_collections_created_by"), table_name="collections")
    op.drop_table("collections")
