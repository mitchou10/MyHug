"""the items of a collection

Revision ID: e1b7c5d94a06
Revises: d0a6b4c83f95
Create Date: 2026-12-10 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e1b7c5d94a06"
down_revision: str | None = "d0a6b4c83f95"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "collection_items",
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(length=10), nullable=False),
        sa.Column("ref", sa.String(length=201), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), server_default="", nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("type IN ('dataset', 'model')", name=op.f("ck_collection_items_type")),
        sa.CheckConstraint("position >= 0", name=op.f("ck_collection_items_position")),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["collections.id"],
            name=op.f("fk_collection_items_collection_id_collections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("collection_id", "type", "ref", name=op.f("pk_collection_items")),
    )
    op.create_index("ix_collection_items_collection_id_position", "collection_items", ["collection_id", "position"])


def downgrade() -> None:
    op.drop_index("ix_collection_items_collection_id_position", table_name="collection_items")
    op.drop_table("collection_items")
