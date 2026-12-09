from sqlalchemy import func, select

from app.models import Trainer
from app.repositories.base import Repository


class TrainerRepository(Repository):
    async def get(self, owner: str, name: str) -> Trainer | None:
        result = await self._db.execute(select(Trainer).where(Trainer.owner == owner, Trainer.name == name))
        return result.scalar_one_or_none()

    def add(self, trainer: Trainer) -> None:
        self._db.add(trainer)

    async def count_of(self, owner_id: str) -> int:
        result = await self._db.execute(select(func.count()).select_from(Trainer).where(Trainer.owner_id == owner_id))
        return result.scalar_one()

    async def usable_by(self, owner_id: str, *, with_shared: bool) -> list[Trainer]:
        """The ones of a person, and with `with_shared` the ones others share, by owner and name."""
        query = select(Trainer)
        if with_shared:
            query = query.where((Trainer.owner_id == owner_id) | Trainer.shared.is_(True))
        else:
            query = query.where(Trainer.owner_id == owner_id)
        result = await self._db.execute(query.order_by(Trainer.owner, Trainer.name))
        return list(result.scalars())

    async def touch(self, trainer: Trainer) -> None:
        """Says it is there: now. (The database clock, so that the beats of one program do not depend on the hosts.)"""
        trainer.last_seen_at = (await self._db.execute(select(func.now()))).scalar_one()
