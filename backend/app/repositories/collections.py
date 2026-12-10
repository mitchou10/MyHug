import uuid
from typing import Literal

from sqlalchemy import String, cast, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import Collection, CollectionItem, CollectionLike
from app.repositories.base import Repository


def _like_pattern(text: str) -> str:
    """What to look for in a search, with the characters that mean something to LIKE taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


Sort = Literal["updated", "likes"]


class CollectionRepository(Repository):
    async def get_by_slug(self, owner: str, slug: str) -> Collection | None:
        result = await self._db.execute(select(Collection).where(Collection.owner == owner, Collection.slug == slug))
        return result.scalar_one_or_none()

    async def slugs_like(self, owner: str, base: str) -> set[str]:
        """The slugs of a person that are `base` or `base-2`, `base-3`...: what the next one must not be."""
        found = await self._db.execute(
            select(Collection.slug).where(
                Collection.owner == owner,
                or_(Collection.slug == base, Collection.slug.startswith(base + "-", autoescape=True)),
            )
        )
        return set(found.scalars())

    def add(self, collection: Collection) -> None:
        self._db.add(collection)

    async def delete(self, collection: Collection) -> None:
        await self._db.execute(delete(Collection).where(Collection.id == collection.id))

    async def page(
        self,
        *,
        user_id: str,
        query: str | None,
        owner: str | None,
        holds: str | None = None,
        sort: Sort,
        limit: int,
        offset: int,
    ) -> tuple[list[Collection], int]:
        """One page of the collections the person may see (the public ones and their own), the latest changed first
        (or the most liked), and how many there are in all. `query` is looked for in the address, the title and the
        description."""
        conditions = [or_(Collection.visibility == "public", Collection.created_by == user_id)]
        if owner:
            conditions.append(Collection.owner == owner.lower())
        if holds:
            kind, _, ref = holds.partition(":")
            conditions.append(
                Collection.id.in_(
                    select(CollectionItem.collection_id).where(
                        CollectionItem.type == kind, CollectionItem.ref == ref.lower()
                    )
                )
            )
        if query:
            pattern = _like_pattern(query.strip())
            address = Collection.owner + "/" + Collection.slug
            conditions.append(
                or_(
                    *(
                        cast(c, String).ilike(pattern, escape="\\")
                        for c in (address, Collection.title, Collection.description)
                    )
                )
            )
        order = (
            (Collection.likes_count.desc(), Collection.updated_at.desc(), Collection.id.desc())
            if sort == "likes"
            else (Collection.updated_at.desc(), Collection.id.desc())
        )
        rows = await self._db.execute(
            select(Collection).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
        total = await self._db.execute(select(func.count()).select_from(Collection).where(*conditions))
        return list(rows.scalars()), total.scalar_one()

    # ---- the items

    async def items_of(self, collection_id: uuid.UUID) -> list[CollectionItem]:
        found = await self._db.execute(
            select(CollectionItem)
            .where(CollectionItem.collection_id == collection_id)
            .order_by(CollectionItem.position, CollectionItem.added_at)
        )
        return list(found.scalars())

    async def counts(self, collection_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not collection_ids:
            return {}
        found = await self._db.execute(
            select(CollectionItem.collection_id, func.count())
            .where(CollectionItem.collection_id.in_(collection_ids))
            .group_by(CollectionItem.collection_id)
        )
        return {collection_id: count for collection_id, count in found.all()}

    async def get_item(self, collection_id: uuid.UUID, type: str, ref: str) -> CollectionItem | None:
        found = await self._db.execute(
            select(CollectionItem).where(
                CollectionItem.collection_id == collection_id, CollectionItem.type == type, CollectionItem.ref == ref
            )
        )
        return found.scalar_one_or_none()

    def add_item(self, item: CollectionItem) -> None:
        self._db.add(item)

    async def delete_item(self, item: CollectionItem) -> None:
        await self._db.execute(
            delete(CollectionItem).where(
                CollectionItem.collection_id == item.collection_id,
                CollectionItem.type == item.type,
                CollectionItem.ref == item.ref,
            )
        )

    # ---- the likes

    async def is_liked(self, collection_id: uuid.UUID, user_id: str) -> bool:
        found = await self._db.execute(
            select(CollectionLike.user_id).where(
                CollectionLike.collection_id == collection_id, CollectionLike.user_id == user_id
            )
        )
        return found.first() is not None

    async def liked_among(self, collection_ids: list[uuid.UUID], user_id: str) -> set[uuid.UUID]:
        if not collection_ids:
            return set()
        found = await self._db.execute(
            select(CollectionLike.collection_id).where(
                CollectionLike.collection_id.in_(collection_ids), CollectionLike.user_id == user_id
            )
        )
        return set(found.scalars())

    async def like(self, collection_id: uuid.UUID, user_id: str) -> None:
        """Does nothing if the person already likes it: the count goes up only when a like is really added."""
        added = await self._db.execute(
            pg_insert(CollectionLike)
            .values(collection_id=collection_id, user_id=user_id)
            .on_conflict_do_nothing()
            .returning(CollectionLike.collection_id)
        )
        if added.first() is not None:
            await self._db.execute(
                update(Collection).where(Collection.id == collection_id).values(likes_count=Collection.likes_count + 1)
            )

    async def unlike(self, collection_id: uuid.UUID, user_id: str) -> None:
        removed = await self._db.execute(
            delete(CollectionLike)
            .where(CollectionLike.collection_id == collection_id, CollectionLike.user_id == user_id)
            .returning(CollectionLike.collection_id)
        )
        if removed.first() is not None:
            await self._db.execute(
                update(Collection).where(Collection.id == collection_id).values(likes_count=Collection.likes_count - 1)
            )

    async def likes_count(self, collection_id: uuid.UUID) -> int:
        found = await self._db.execute(select(Collection.likes_count).where(Collection.id == collection_id))
        return found.scalar_one()
