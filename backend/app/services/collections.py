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

from app.models import Collection
from app.repositories.collections import CollectionRepository
from app.services.actor import Actor
from app.services.datasets import namespace_of
from app.services.errors import CollectionNotFound, DuplicateName, NotAllowed

SLUG_MAX = 100
TRIES = 5


@dataclass(frozen=True)
class CollectionView:
    """A collection with what depends on who looks at it."""

    collection: Collection
    can_edit: bool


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
    def __init__(self, collections: CollectionRepository) -> None:
        self._collections = collections

    @staticmethod
    def _view(actor: Actor, collection: Collection) -> CollectionView:
        return CollectionView(collection, collection.created_by == actor.user_id)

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
        return self._view(actor, await self._readable(actor, owner, slug))

    async def list_page(
        self, actor: Actor, *, query: str | None, owner: str | None, limit: int, offset: int
    ) -> tuple[list[CollectionView], int]:
        found, total = await self._collections.page(
            user_id=actor.user_id, query=query, owner=owner, limit=limit, offset=offset
        )
        return [self._view(actor, c) for c in found], total

    async def update(self, actor: Actor, owner: str, slug: str, changes: dict[str, Any]) -> CollectionView:
        """Changes what is in `changes`. The address stays: a link to the collection must keep working."""
        collection = await self._own(actor, owner, slug)
        for column, value in changes.items():
            setattr(collection, column, value.strip() if isinstance(value, str) else value)
        collection.updated_at = datetime.now(UTC)
        await self._collections.commit()
        return self._view(actor, collection)

    async def delete(self, actor: Actor, owner: str, slug: str) -> None:
        collection = await self._own(actor, owner, slug)
        await self._collections.delete(collection)
        await self._collections.commit()
