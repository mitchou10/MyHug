"""text to text tasks

Revision ID: b4e0f8a27d39
Revises: a3d9e7f16c28
Create Date: 2026-12-10 15:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b4e0f8a27d39"
down_revision: str | None = "a3d9e7f16c28"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "classification", "ner", "qa", "regression", "row_label", "cell_review", "column_schema", "image_detection",
    "image_segmentation", "image_polyline", "image_keypoints", "image_classification", "image_caption", "image_vqa",
    "image_rating", "audio_classification", "audio_segments", "audio_transcription", "audio_caption", "audio_rating",
    "video_classification", "video_segments", "video_tracking", "video_caption", "video_rating",
    "timeseries_classification", "timeseries_segments", "timeseries_caption", "timeseries_rating",
)  # fmt: skip


def _types(names: tuple[str, ...]) -> str:
    return f"type IN ({', '.join(repr(n) for n in names)})"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", type_="check")
    op.create_check_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", _types((*BEFORE, "text_to_text")))


def downgrade() -> None:
    op.execute("DELETE FROM annotation_tasks WHERE type = 'text_to_text'")
    op.drop_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", type_="check")
    op.create_check_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", _types(BEFORE))
