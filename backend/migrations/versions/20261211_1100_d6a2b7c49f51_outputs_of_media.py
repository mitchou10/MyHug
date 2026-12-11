"""a model can give back an image, a sound or a video

Revision ID: d6a2b7c49f51
Revises: c5f1a9b38e40
Create Date: 2026-12-11 11:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d6a2b7c49f51"
down_revision: str | None = "c5f1a9b38e40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = ("labels", "boxes", "text", "values", "json")
AFTER = (*BEFORE, "image", "audio", "video")


def _check(names: tuple[str, ...]) -> str:
    return f"output_kind IN ({', '.join(repr(n) for n in names)})"


def upgrade() -> None:
    op.drop_constraint("output_kind", "model_endpoints", type_="check")
    op.create_check_constraint("output_kind", "model_endpoints", _check(AFTER))


def downgrade() -> None:
    # An endpoint that gives back media cannot be described by the older kinds: it is `json`.
    op.execute("UPDATE model_endpoints SET output_kind = 'json' WHERE output_kind IN ('image', 'audio', 'video')")
    op.drop_constraint("output_kind", "model_endpoints", type_="check")
    op.create_check_constraint("output_kind", "model_endpoints", _check(BEFORE))
