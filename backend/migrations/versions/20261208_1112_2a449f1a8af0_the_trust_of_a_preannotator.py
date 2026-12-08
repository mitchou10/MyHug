"""the trust of a preannotator

Revision ID: 2a449f1a8af0
Revises: 3fe35534fbf7
Create Date: 2026-12-08 11:12:39.725025
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2a449f1a8af0"
down_revision: str | None = "3fe35534fbf7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "access_tokens",
        "scope",
        existing_type=sa.VARCHAR(length=5),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
    # A token that only preannotates is a third scope: the constraint is dropped and made again with it.
    op.drop_constraint(op.f("ck_access_tokens_scope"), "access_tokens", type_="check")
    op.create_check_constraint(
        op.f("ck_access_tokens_scope"), "access_tokens", "scope IN ('read', 'write', 'preannotator')"
    )
    op.add_column(
        "datasets", sa.Column("allow_external_preannotators", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("datasets", "allow_external_preannotators")
    op.execute("DELETE FROM access_tokens WHERE scope = 'preannotator'")
    op.drop_constraint(op.f("ck_access_tokens_scope"), "access_tokens", type_="check")
    op.create_check_constraint(op.f("ck_access_tokens_scope"), "access_tokens", "scope IN ('read', 'write')")
    op.alter_column(
        "access_tokens",
        "scope",
        existing_type=sa.String(length=20),
        type_=sa.VARCHAR(length=5),
        existing_nullable=False,
    )
