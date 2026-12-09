from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import ModelAliasMove
from app.services.model_aliases import AliasView

# What a version is called by a call: its number, or an alias.
Ref = Annotated[str, StringConstraints(min_length=1, max_length=50)]


class AliasSet(BaseModel):
    """Where an alias points: a version, by its number or by another alias."""

    model_config = ConfigDict(extra="forbid")

    version: int | Ref = Field(description="A number, or the name of an alias: the version it points to")


class AliasOut(BaseModel):
    name: str
    version: int
    # `latest`: the highest number, kept by the platform. Nobody moves it.
    automatic: bool
    set_by_username: str | None
    set_at: datetime | None

    @classmethod
    def of(cls, view: AliasView) -> "AliasOut":
        return cls(
            name=view.name,
            version=view.version,
            automatic=view.automatic,
            set_by_username=view.set_by_username,
            set_at=view.set_at,
        )


class AliasMoveOut(BaseModel):
    alias: str
    action: str = Field(description="`set` (made or moved) or `removed`")
    from_version: int | None
    to_version: int | None
    moved_by_username: str
    moved_at: datetime

    @classmethod
    def of(cls, move: ModelAliasMove) -> "AliasMoveOut":
        return cls(
            alias=move.alias,
            action=move.action,
            from_version=move.from_version,
            to_version=move.to_version,
            moved_by_username=move.moved_by_username,
            moved_at=move.moved_at,
        )
