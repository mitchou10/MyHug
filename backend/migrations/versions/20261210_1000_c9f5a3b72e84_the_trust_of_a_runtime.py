"""the trust of a runtime

Revision ID: c9f5a3b72e84
Revises: b8e4f2a61d73
Create Date: 2026-12-10 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9f5a3b72e84"
down_revision: str | None = "b8e4f2a61d73"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A token that only serves a model is a fifth scope: the constraint is made again with it.
    op.drop_constraint(op.f("ck_access_tokens_scope"), "access_tokens", type_="check")
    op.create_check_constraint(
        op.f("ck_access_tokens_scope"),
        "access_tokens",
        "scope IN ('read', 'write', 'preannotator', 'trainer', 'model')",
    )
    # The inputs of the calls go to the person who runs a runtime: a program of somebody who cannot edit the model
    # serves it only when an editor said so.
    op.add_column("models", sa.Column("allow_external_runtimes", sa.Boolean(), server_default="false", nullable=False))


def downgrade() -> None:
    op.drop_column("models", "allow_external_runtimes")
    op.execute("DELETE FROM access_tokens WHERE scope = 'model'")
    op.drop_constraint(op.f("ck_access_tokens_scope"), "access_tokens", type_="check")
    op.create_check_constraint(
        op.f("ck_access_tokens_scope"),
        "access_tokens",
        "scope IN ('read', 'write', 'preannotator', 'trainer')",
    )
