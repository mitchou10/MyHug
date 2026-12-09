"""the declared metrics and the headline of a version

Revision ID: e5b81c47a0d9
Revises: d41a7e93b6c2
Create Date: 2026-12-09 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5b81c47a0d9"
down_revision: str | None = "d41a7e93b6c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_evaluations", sa.Column("headline", sa.String(length=40), nullable=True))
    op.drop_constraint(op.f("ck_model_evaluations_source"), "model_evaluations", type_="check")
    op.create_check_constraint(
        op.f("ck_model_evaluations_source"),
        "model_evaluations",
        "source IN ('predictions', 'endpoint', 'inference', 'declared')",
    )
    op.create_check_constraint(
        op.f("ck_model_evaluations_declared_is_done"), "model_evaluations", "source <> 'declared' OR status = 'done'"
    )
    op.create_index(
        "uq_model_evaluations_headline",
        "model_evaluations",
        ["version_id"],
        unique=True,
        postgresql_where=sa.text("headline IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_model_evaluations_headline", table_name="model_evaluations")
    op.drop_constraint(op.f("ck_model_evaluations_declared_is_done"), "model_evaluations", type_="check")
    op.execute("DELETE FROM model_evaluations WHERE source = 'declared'")
    op.drop_constraint(op.f("ck_model_evaluations_source"), "model_evaluations", type_="check")
    op.create_check_constraint(
        op.f("ck_model_evaluations_source"), "model_evaluations", "source IN ('predictions', 'endpoint', 'inference')"
    )
    op.drop_column("model_evaluations", "headline")
