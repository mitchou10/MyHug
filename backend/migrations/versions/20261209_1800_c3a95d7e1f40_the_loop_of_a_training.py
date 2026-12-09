"""the loop of a training

Revision ID: c3a95d7e1f40
Revises: b7d41c0e52a8
Create Date: 2026-12-09 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3a95d7e1f40"
down_revision: str | None = "b7d41c0e52a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("training_jobs", sa.Column("retrain_after", sa.Integer(), nullable=True))
    op.create_check_constraint(
        op.f("ck_training_jobs_retrain_after"), "training_jobs", "retrain_after IS NULL OR retrain_after >= 1"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_training_jobs_retrain_after"), "training_jobs", type_="check")
    op.drop_column("training_jobs", "retrain_after")
