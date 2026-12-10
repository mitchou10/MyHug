"""the ratings of an element

Revision ID: a3d9e7f16c28
Revises: f2c8d6e05b17
Create Date: 2026-12-10 14:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a3d9e7f16c28"
down_revision: str | None = "f2c8d6e05b17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "classification", "ner", "qa", "regression", "row_label", "cell_review", "column_schema", "image_detection",
    "image_segmentation", "image_polyline", "image_keypoints", "image_classification", "image_caption", "image_vqa",
    "audio_classification", "audio_segments", "audio_transcription", "audio_caption", "video_classification",
    "video_segments", "video_tracking", "video_caption", "timeseries_classification", "timeseries_segments",
    "timeseries_caption",
)  # fmt: skip
RATINGS = ("image_rating", "audio_rating", "video_rating", "timeseries_rating")


def _types(names: tuple[str, ...]) -> str:
    return f"type IN ({', '.join(repr(n) for n in names)})"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", type_="check")
    op.create_check_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", _types((*BEFORE, *RATINGS)))


def downgrade() -> None:
    op.execute(
        "DELETE FROM annotation_tasks WHERE type IN ('image_rating', 'audio_rating', 'video_rating', 'timeseries_rating')"
    )
    op.drop_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", type_="check")
    op.create_check_constraint(op.f("ck_annotation_tasks_type"), "annotation_tasks", _types(BEFORE))
