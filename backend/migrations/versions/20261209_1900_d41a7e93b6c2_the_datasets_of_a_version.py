"""the datasets a version was trained on

Revision ID: d41a7e93b6c2
Revises: 0f52ec8fa020
Create Date: 2026-12-09 19:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d41a7e93b6c2"
down_revision: str | None = "0f52ec8fa020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_version_datasets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=True),
        sa.Column("address", sa.String(length=201), nullable=False),
        sa.Column("dataset_version", sa.Integer(), nullable=True),
        sa.Column("split", sa.String(length=50), nullable=True),
        sa.Column("task", sa.String(length=40), nullable=True),
        sa.Column("rows", sa.Integer(), nullable=True),
        sa.Column("role", sa.String(length=12), server_default="train", nullable=False),
        sa.Column("private", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "dataset_version IS NULL OR dataset_version >= 1", name=op.f("ck_model_version_datasets_dataset_version")
        ),
        sa.CheckConstraint(
            "role IN ('train', 'validation', 'pretrain', 'fine-tune')", name=op.f("ck_model_version_datasets_role")
        ),
        sa.CheckConstraint("rows IS NULL OR rows >= 0", name=op.f("ck_model_version_datasets_rows")),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name=op.f("fk_model_version_datasets_dataset_id_datasets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["model_versions.id"],
            name=op.f("fk_model_version_datasets_version_id_model_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_model_version_datasets")),
    )
    op.create_index(op.f("ix_model_version_datasets_dataset_id"), "model_version_datasets", ["dataset_id"])
    op.create_index(op.f("ix_model_version_datasets_version_id"), "model_version_datasets", ["version_id"])
    op.add_column(
        "model_uploads",
        sa.Column("trained_on", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
    )
    # What authors typed on a model becomes links of its latest version, with no version of the dataset (it was never
    # said). A model with no version has nowhere to keep them: they are not kept.
    op.execute(
        """
        INSERT INTO model_version_datasets (id, version_id, dataset_id, address, role, private)
        SELECT gen_random_uuid(), v.id, d.id, lower(address.value), 'train', coalesce(d.visibility = 'private', false)
        FROM models m
        CROSS JOIN LATERAL unnest(m.trained_on) AS address(value)
        JOIN LATERAL (
            SELECT id FROM model_versions WHERE model_id = m.id ORDER BY number DESC LIMIT 1
        ) v ON true
        LEFT JOIN datasets d ON lower(d.owner) || '/' || lower(d.name) = lower(address.value)
        """
    )
    op.drop_column("models", "trained_on")


def downgrade() -> None:
    op.add_column(
        "models",
        sa.Column("trained_on", postgresql.ARRAY(sa.String(length=201)), server_default="{}", nullable=False),
    )
    op.execute(
        """
        UPDATE models m SET trained_on = coalesce((
            SELECT array_agg(DISTINCT l.address ORDER BY l.address)
            FROM model_version_datasets l JOIN model_versions v ON v.id = l.version_id
            WHERE v.model_id = m.id
        ), '{}')
        """
    )
    op.drop_column("model_uploads", "trained_on")
    op.drop_index(op.f("ix_model_version_datasets_version_id"), table_name="model_version_datasets")
    op.drop_index(op.f("ix_model_version_datasets_dataset_id"), table_name="model_version_datasets")
    op.drop_table("model_version_datasets")
