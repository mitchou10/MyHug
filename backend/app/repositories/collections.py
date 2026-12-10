from sqlalchemy import String, cast, delete, func, or_, select

from app.models import Collection
from app.repositories.base import Repository


def _like_pattern(text: str) -> str:
    """What to look for in a search, with the characters that mean something to LIKE taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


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
        self, *, user_id: str, query: str | None, owner: str | None, limit: int, offset: int
    ) -> tuple[list[Collection], int]:
        """One page of the collections the person may see (the public ones and their own), the latest changed first,
        and how many there are in all. `query` is looked for in the address, the title and the description."""
        conditions = [or_(Collection.visibility == "public", Collection.created_by == user_id)]
        if owner:
            conditions.append(Collection.owner == owner.lower())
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
        rows = await self._db.execute(
            select(Collection)
            .where(*conditions)
            .order_by(Collection.updated_at.desc(), Collection.id.desc())
            .limit(limit)
            .offset(offset)
        )
        total = await self._db.execute(select(func.count()).select_from(Collection).where(*conditions))
        return list(rows.scalars()), total.scalar_one()
