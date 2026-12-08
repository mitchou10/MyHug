"""remove the references to MLflow from the versions of the models

Revision ID: 7d2f4a6b8c10
Revises: 5c1e7a3b9d24
Create Date: 2026-12-09 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7d2f4a6b8c10"
down_revision: str | None = "5c1e7a3b9d24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(
        "uq_model_versions_mlflow",
        table_name="model_versions",
        postgresql_where=sa.text("mlflow_name IS NOT NULL"),
    )
    op.drop_constraint(op.f("ck_model_versions_mlflow"), "model_versions", type_="check")
    op.drop_column("model_versions", "mlflow_run_id")
    op.drop_column("model_versions", "mlflow_version")
    op.drop_column("model_versions", "mlflow_name")


def downgrade() -> None:
    op.add_column("model_versions", sa.Column("mlflow_name", sa.String(length=255), nullable=True))
    op.add_column("model_versions", sa.Column("mlflow_version", sa.String(length=50), nullable=True))
    op.add_column("model_versions", sa.Column("mlflow_run_id", sa.String(length=64), nullable=True))
    op.create_check_constraint(
        "ck_model_versions_mlflow", "model_versions", "(mlflow_name IS NULL) = (mlflow_version IS NULL)"
    )
    op.create_index(
        "uq_model_versions_mlflow",
        "model_versions",
        ["mlflow_name", "mlflow_version"],
        unique=True,
        postgresql_where=sa.text("mlflow_name IS NOT NULL"),
    )
