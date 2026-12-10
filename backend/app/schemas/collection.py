import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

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
    # How many datasets and models it holds.
    items_count: int = 0
    likes: int = Field(validation_alias=AliasChoices("likes_count", "likes"), default=0)
    liked_by_me: bool = False

    @classmethod
    def of(cls, view: CollectionView) -> "CollectionOut":
        return cls.model_validate(view.collection).model_copy(
            update={"can_edit": view.can_edit, "items_count": view.count, "liked_by_me": view.liked}
        )


class CollectionDetailOut(CollectionOut):
    """One collection with what it holds, in order: only the references and the notes, never a copy of a dataset or a
    model (the page asks for each, and so shows what its reader may see)."""

    items: list["CollectionItemOut"] = Field(default_factory=list)

    @classmethod
    def of(cls, view: CollectionView) -> "CollectionDetailOut":
        base = CollectionOut.of(view)
        return cls(**base.model_dump(), items=[CollectionItemOut.model_validate(i) for i in view.items or []])


Ref = Annotated[
    str,
    BeforeValidator(lambda value: value.strip().lower() if isinstance(value, str) else value),
    StringConstraints(pattern=r"^[a-z0-9._-]+/[a-z0-9._-]+$", max_length=201),
]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ItemType = Literal["dataset", "model"]


class CollectionItemIn(BaseModel):
    """A dataset or a model to put at the end of a collection, as `owner/name`, with why it is there."""

    model_config = ConfigDict(extra="forbid")

    type: ItemType
    ref: Ref
    note: Note = ""


class CollectionItemChange(BaseModel):
    """What to change in an item: its note (empty: no note) and/or its place (0 is the first)."""

    model_config = ConfigDict(extra="forbid")

    note: Note | None = None
    position: int | None = Field(None, ge=0, le=10_000)

    @model_validator(mode="after")
    def something_to_change(self) -> "CollectionItemChange":
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("A field that is sent cannot be null")
        return self


class CollectionItemRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: ItemType
    ref: Ref


class CollectionOrderIn(BaseModel):
    """The whole order: every item of the collection once, nothing else."""

    model_config = ConfigDict(extra="forbid")

    items: list[CollectionItemRef] = Field(max_length=1000)


class CollectionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    type: ItemType
    ref: str
    note: str
    position: int
    added_at: datetime
