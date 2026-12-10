"""the likes of a collection

Revision ID: f2c8d6e05b17
Revises: e1b7c5d94a06
Create Date: 2026-12-10 13:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2c8d6e05b17"
down_revision: str | None = "e1b7c5d94a06"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("collections", sa.Column("likes_count", sa.Integer(), server_default="0", nullable=False))
    op.create_check_constraint(op.f("ck_collections_likes_count"), "collections", "likes_count >= 0")
    op.create_table(
        "collection_likes",
        sa.Column("collection_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["collections.id"],
            name=op.f("fk_collection_likes_collection_id_collections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("collection_id", "user_id", name=op.f("pk_collection_likes")),
    )
    op.create_index("ix_collection_likes_user_id", "collection_likes", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_collection_likes_user_id", table_name="collection_likes")
    op.drop_table("collection_likes")
    op.drop_constraint(op.f("ck_collections_likes_count"), "collections", type_="check")
    op.drop_column("collections", "likes_count")
