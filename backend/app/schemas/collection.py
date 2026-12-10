import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

from app.schemas.dataset import Visibility
from app.services.collections import CollectionView

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class CollectionIn(BaseModel):
    """A collection to make, in your own name. Its address is `{your name}/{slug}`, the slug is made from the title."""

    model_config = ConfigDict(extra="forbid")

    title: Title
    description: Description = ""
    visibility: Visibility = "public"

    @field_validator("title")
    @classmethod
    def _readable_title(cls, value: str) -> str:
        if not any(c.isalnum() for c in value):
            raise ValueError("A title has at least one letter or digit")
        return value


class CollectionChange(BaseModel):
    """What to change: the fields that are not sent stay as they are, and at least one is needed. The address does not
    change with the title."""

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    description: Description | None = None
    visibility: Visibility | None = None

    @model_validator(mode="after")
    def something_to_change(self) -> "CollectionChange":
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("A field that is sent cannot be null")
        return self


class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner: str
    slug: str
    title: str
    description: str
    visibility: Visibility
    created_by_username: str
    created_at: datetime
    updated_at: datetime
    # Whether the person who asks may change or delete it: its owner, nobody else.
    can_edit: bool = False

    @classmethod
    def of(cls, view: CollectionView) -> "CollectionOut":
        return cls.model_validate(view.collection).model_copy(update={"can_edit": view.can_edit})
