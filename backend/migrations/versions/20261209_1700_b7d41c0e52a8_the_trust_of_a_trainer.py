"""the trust of a trainer

Revision ID: b7d41c0e52a8
Revises: 9264048c5396
Create Date: 2026-12-09 17:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d41c0e52a8"
down_revision: str | None = "9264048c5396"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A token that only serves trainers is a fourth scope: the constraint is made again with it.
    op.drop_constraint(op.f("ck_access_tokens_scope"), "access_tokens", type_="check")
    op.create_check_constraint(
        op.f("ck_access_tokens_scope"), "access_tokens", "scope IN ('read', 'write', 'preannotator', 'trainer')"
    )
    # A trainer takes the answers too: its own switch, off for every dataset until its owner says otherwise.
    op.add_column(
        "datasets", sa.Column("allow_external_trainers", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("datasets", "allow_external_trainers")
    op.execute("DELETE FROM access_tokens WHERE scope = 'trainer'")
    op.drop_constraint(op.f("ck_access_tokens_scope"), "access_tokens", type_="check")
    op.create_check_constraint(
        op.f("ck_access_tokens_scope"), "access_tokens", "scope IN ('read', 'write', 'preannotator')"
    )
