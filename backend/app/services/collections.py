"""The collections: selections of datasets and models that a person keeps. A collection is seen by everybody when it is
public, by its owner only when it is private (an admin does not see a private one: it is nobody else's), and changed by
its owner alone."""

import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.models import Collection, CollectionItem
from app.repositories.collections import CollectionRepository, Sort
from app.services.actor import Actor
from app.services.dataset_access import DatasetAccess
from app.services.datasets import namespace_of
from app.services.errors import (
    CollectionItemNotFound,
    CollectionItemTaken,
    CollectionNotFound,
    DatasetNotFound,
    DuplicateName,
    InvalidCollectionItem,
    ModelNotFound,
    NotAllowed,
)
from app.services.model_access import ModelAccess

SLUG_MAX = 100
TRIES = 5


@dataclass(frozen=True)
class CollectionView:
    """A collection with what depends on who looks at it."""

    collection: Collection
    can_edit: bool
    # How many it holds, and (for one collection, not a list) which, in order.
    count: int = 0
    items: list[CollectionItem] | None = None
    # Whether the person who asks likes it.
    liked: bool = False


def slugify(title: str) -> str:
    """The address part of a title: lower case letters and digits, with dashes between, accents taken off."""
    plain = unicodedata.normalize("NFD", title.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:SLUG_MAX].strip("-") or "collection"


def free_slug(base: str, taken: set[str]) -> str:
    """`base`, or `base-2`, `base-3`... the first that is not taken (the base is cut to leave room for the number)."""
    if base not in taken:
        return base
    n = 2
    while True:
        suffix = f"-{n}"
        slug = base[: SLUG_MAX - len(suffix)].rstrip("-") + suffix
        if slug not in taken:
            return slug
        n += 1


class CollectionService:
    def __init__(self, collections: CollectionRepository, datasets: DatasetAccess, models: ModelAccess) -> None:
        self._collections = collections
        self._datasets = datasets
        self._models = models

    @staticmethod
    def _view(
        actor: Actor,
        collection: Collection,
        items: list[CollectionItem] | None = None,
        count: int | None = None,
        liked: bool = False,
    ) -> CollectionView:
        found = len(items) if items is not None else 0
        total = found if count is None else count
        return CollectionView(collection, collection.created_by == actor.user_id, total, items, liked)

    async def _readable(self, actor: Actor, owner: str, slug: str) -> Collection:
        """The collection, or CollectionNotFound: a private one that is not yours looks like it does not exist."""
        found = await self._collections.get_by_slug(owner.lower(), slug.lower())
        if found is None or (found.visibility != "public" and found.created_by != actor.user_id):
            raise CollectionNotFound
        return found

    async def _own(self, actor: Actor, owner: str, slug: str) -> Collection:
        """The collection, when it is the actor's: NotAllowed for one they can only read."""
        found = await self._readable(actor, owner, slug)
        if found.created_by != actor.user_id:
            raise NotAllowed
        return found

    async def create(self, actor: Actor, *, title: str, description: str, visibility: str) -> CollectionView:
        owner = namespace_of(actor)
        base = slugify(title)
        for _ in range(TRIES):
            slug = free_slug(base, await self._collections.slugs_like(owner, base))
            collection = Collection(
                id=uuid.uuid4(),
                owner=owner,
                slug=slug,
                title=title.strip(),
                description=description.strip(),
                visibility=visibility,
                created_by=actor.user_id,
                created_by_username=actor.username,
            )
            self._collections.add(collection)
            try:
                await self._collections.commit()
            except IntegrityError:  # two requests took the same slug at once: the database decides, we look again
                await self._collections.rollback()
                continue
            return self._view(actor, collection)
        raise DuplicateName("A free address could not be found for this collection: try again")

    async def get(self, actor: Actor, owner: str, slug: str) -> CollectionView:
        collection = await self._readable(actor, owner, slug)
        items = await self._collections.items_of(collection.id)
        liked = await self._collections.is_liked(collection.id, actor.user_id)
        return self._view(actor, collection, items, None, liked)

    async def list_page(
        self,
        actor: Actor,
        *,
        query: str | None,
        owner: str | None,
        holds: str | None = None,
        sort: Sort,
        limit: int,
        offset: int,
    ) -> tuple[list[CollectionView], int]:
        found, total = await self._collections.page(
            user_id=actor.user_id, query=query, owner=owner, holds=holds, sort=sort, limit=limit, offset=offset
        )
        ids = [c.id for c in found]
        counts = await self._collections.counts(ids)
        liked = await self._collections.liked_among(ids, actor.user_id)
        return [self._view(actor, c, None, counts.get(c.id, 0), c.id in liked) for c in found], total

    async def update(self, actor: Actor, owner: str, slug: str, changes: dict[str, Any]) -> CollectionView:
        """Changes what is in `changes`. The address stays: a link to the collection must keep working."""
        collection = await self._own(actor, owner, slug)
        for column, value in changes.items():
            setattr(collection, column, value.strip() if isinstance(value, str) else value)
        collection.updated_at = datetime.now(UTC)
        await self._collections.commit()
        items = await self._collections.items_of(collection.id)
        liked = await self._collections.is_liked(collection.id, actor.user_id)
        return self._view(actor, collection, items, None, liked)

    async def delete(self, actor: Actor, owner: str, slug: str) -> None:
        collection = await self._own(actor, owner, slug)
        await self._collections.delete(collection)
        await self._collections.commit()

    # ---- the likes

    async def like(self, actor: Actor, owner: str, slug: str) -> tuple[bool, int]:
        """Likes a collection the person can see (a private one is only its owner's); liking it again changes nothing.
        Gives whether they like it and how many do."""
        collection = await self._readable(actor, owner, slug)
        await self._collections.like(collection.id, actor.user_id)
        await self._collections.commit()
        return True, await self._collections.likes_count(collection.id)

    async def unlike(self, actor: Actor, owner: str, slug: str) -> tuple[bool, int]:
        collection = await self._readable(actor, owner, slug)
        await self._collections.unlike(collection.id, actor.user_id)
        await self._collections.commit()
        return False, await self._collections.likes_count(collection.id)

    # ---- the items

    async def _check_visible(self, actor: Actor, type: str, ref: str) -> None:
        """What goes in a collection is something the person can see: a private dataset or model of somebody else
        looks like it does not exist. (Later, when it becomes private or is deleted, it stays: the page shows it as
        missing.)"""
        owner, _, name = ref.partition("/")
        try:
            if type == "dataset":
                await self._datasets.get_readable(actor, owner, name)
            else:
                await self._models.get_readable(actor, owner, name)
        except (DatasetNotFound, ModelNotFound):
            raise InvalidCollectionItem(f"{ref} does not exist, or you cannot see it") from None

    async def _touch(self, collection: Collection) -> None:
        collection.updated_at = datetime.now(UTC)
        await self._collections.commit()

    async def add_item(self, actor: Actor, owner: str, slug: str, *, type: str, ref: str, note: str) -> CollectionItem:
        """Puts a dataset or a model at the end. CollectionItemTaken when it is there, InvalidCollectionItem for one the
        person cannot see or when the collection is full."""
        collection = await self._own(actor, owner, slug)
        items = await self._collections.items_of(collection.id)
        if any(i.type == type and i.ref == ref for i in items):
            raise CollectionItemTaken
        if len(items) >= settings.COLLECTION_ITEMS_MAX:
            raise InvalidCollectionItem(f"A collection holds at most {settings.COLLECTION_ITEMS_MAX} items")
        await self._check_visible(actor, type, ref)
        item = CollectionItem(collection_id=collection.id, type=type, ref=ref, position=len(items), note=note.strip())
        self._collections.add_item(item)
        collection.updated_at = datetime.now(UTC)
        try:
            await self._collections.commit()
        except IntegrityError:  # the same item added at the same time: it is there
            await self._collections.rollback()
            raise CollectionItemTaken from None
        return item

    async def _held(self, collection: Collection, type: str, ref: str) -> tuple[CollectionItem, list[CollectionItem]]:
        items = await self._collections.items_of(collection.id)
        found = next((i for i in items if i.type == type and i.ref == ref), None)
        if found is None:
            raise CollectionItemNotFound
        return found, items

    async def update_item(
        self,
        actor: Actor,
        owner: str,
        slug: str,
        type: str,
        ref: str,
        *,
        note: str | None = None,
        position: int | None = None,
    ) -> CollectionItem:
        """Writes the note of an item (empty: no note) and/or moves it to a place (0 is the first); the others keep
        their order."""
        collection = await self._own(actor, owner, slug)
        item, items = await self._held(collection, type, ref)
        if position is not None and position >= len(items):
            raise InvalidCollectionItem(f"There are {len(items)} items: a place is from 0 to {len(items) - 1}")
        if note is not None:
            item.note = note.strip()
        if position is not None:
            items.remove(item)
            items.insert(position, item)
            for number, one in enumerate(items):
                one.position = number
        await self._touch(collection)
        return item

    async def remove_item(self, actor: Actor, owner: str, slug: str, type: str, ref: str) -> None:
        collection = await self._own(actor, owner, slug)
        item, items = await self._held(collection, type, ref)
        await self._collections.delete_item(item)
        for number, one in enumerate(i for i in items if i is not item):
            one.position = number
        await self._touch(collection)

    async def reorder(self, actor: Actor, owner: str, slug: str, order: list[tuple[str, str]]) -> list[CollectionItem]:
        """Replaces the whole order in one call: it must name every item once, and nothing else."""
        collection = await self._own(actor, owner, slug)
        items = await self._collections.items_of(collection.id)
        by_key = {(i.type, i.ref): i for i in items}
        if len(set(order)) != len(order) or set(order) != set(by_key):
            raise InvalidCollectionItem("The order names every item of the collection once, and nothing else")
        for number, key in enumerate(order):
            by_key[key].position = number
        await self._touch(collection)
        return sorted(items, key=lambda i: i.position)
