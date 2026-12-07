"""the captions are those of any kind of element

Revision ID: eca4a8d5c3c4
Revises: b1947384b0ce
Create Date: 2026-12-08 00:02:24.535527
"""

from collections.abc import Sequence

from alembic import op

revision: str = "eca4a8d5c3c4"
down_revision: str | None = "b1947384b0ce"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.rename_table("image_captions", "annotation_captions")
    op.execute("ALTER TABLE annotation_captions RENAME CONSTRAINT pk_image_captions TO pk_annotation_captions")
    op.execute(
        "ALTER TABLE annotation_captions RENAME CONSTRAINT fk_image_captions_annotation_id_annotations "
        "TO fk_annotation_captions_annotation_id_annotations"
    )
    op.execute(
        "ALTER TABLE annotation_captions RENAME CONSTRAINT uq_image_captions_position TO uq_annotation_captions_position"
    )
    op.execute("ALTER INDEX ix_image_captions_annotation_id RENAME TO ix_annotation_captions_annotation_id")


def downgrade() -> None:
    op.execute("ALTER INDEX ix_annotation_captions_annotation_id RENAME TO ix_image_captions_annotation_id")
    op.execute(
        "ALTER TABLE annotation_captions RENAME CONSTRAINT uq_annotation_captions_position TO uq_image_captions_position"
    )
    op.execute(
        "ALTER TABLE annotation_captions RENAME CONSTRAINT fk_annotation_captions_annotation_id_annotations "
        "TO fk_image_captions_annotation_id_annotations"
    )
    op.execute("ALTER TABLE annotation_captions RENAME CONSTRAINT pk_annotation_captions TO pk_image_captions")
    op.rename_table("annotation_captions", "image_captions")
