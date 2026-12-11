"""preference tasks

Revision ID: c5f1a9b38e40
Revises: b4e0f8a27d39
Create Date: 2026-12-11 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c5f1a9b38e40"
down_revision: str | None = "b4e0f8a27d39"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "classification", "ner", "qa", "regression", "row_label", "cell_review", "column_schema", "image_detection",
    "image_segmentation", "image_polyline", "image_keypoints", "image_classification", "image_caption", "image_vqa",
    "image_rating", "audio_classification", "audio_segments", "audio_transcription", "audio_caption", "audio_rating",
    "video_classification", "video_segments", "video_tracking", "video_caption", "video_rating",
    "timeseries_classification", "timeseries_segments", "timeseries_caption", "timeseries_rating", "text_to_text",
)  # fmt: skip


def _types(names: tuple[str, ...]) -> str:
    return f"type IN ({', '.join(repr(n) for n in names)})"


def upgrade() -> None:
    op.add_column(
        "annotations",
        sa.Column("criteria", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )
    op.add_column("annotations", sa.Column("shown_first", sa.String(length=1), nullable=True))
    op.drop_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", type_="check")
    op.create_check_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", _types((*BEFORE, "preference")))


def downgrade() -> None:
    op.execute("DELETE FROM annotation_tasks WHERE type = 'preference'")
    op.drop_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", type_="check")
    op.create_check_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", _types(BEFORE))
    op.drop_column("annotations", "shown_first")
    op.drop_column("annotations", "criteria")
