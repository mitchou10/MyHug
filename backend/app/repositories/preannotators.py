import uuid

from sqlalchemy import func, select

from app.models import Preannotator
from app.repositories.base import Repository


class PreannotatorRepository(Repository):
    async def get(self, owner: str, name: str) -> Preannotator | None:
        result = await self._db.execute(
            select(Preannotator).where(Preannotator.owner == owner, Preannotator.name == name)
        )
        return result.scalar_one_or_none()

    def add(self, preannotator: Preannotator) -> None:
        self._db.add(preannotator)

    async def count_of(self, owner_id: str) -> int:
        result = await self._db.execute(
            select(func.count()).select_from(Preannotator).where(Preannotator.owner_id == owner_id)
        )
        return result.scalar_one()

    async def usable_by(self, owner_id: str, *, with_shared: bool) -> list[Preannotator]:
        """The ones of a person, and with `with_shared` the ones others share, by owner and name."""
        query = select(Preannotator)
        if with_shared:
            query = query.where((Preannotator.owner_id == owner_id) | Preannotator.shared.is_(True))
        else:
            query = query.where(Preannotator.owner_id == owner_id)
        result = await self._db.execute(query.order_by(Preannotator.owner, Preannotator.name))
        return list(result.scalars())

    async def get_by_id(self, preannotator_id: uuid.UUID) -> Preannotator | None:
        return await self._db.get(Preannotator, preannotator_id)

    async def touch(self, preannotator: Preannotator) -> None:
        """Says it is there: now. (The database clock, so that the beats of one program do not depend on the hosts.)"""
        preannotator.last_seen_at = (await self._db.execute(select(func.now()))).scalar_one()
