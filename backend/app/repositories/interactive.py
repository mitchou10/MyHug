import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models import InteractiveCall
from app.models.preannotation import CALL_PENDING, CALL_TAKEN
from app.repositories.base import Repository


class InteractiveRepository(Repository):
    def add(self, call: InteractiveCall) -> None:
        self._db.add(call)

    async def get(self, call_id: uuid.UUID) -> InteractiveCall | None:
        return await self._db.get(InteractiveCall, call_id)

    async def reload(self, call: InteractiveCall) -> None:
        """What the preannotator wrote since: the call as the database has it now."""
        await self._db.refresh(call)

    async def now(self) -> datetime:
        return (await self._db.execute(select(func.now()))).scalar_one()

    async def calls_since(self, requested_by: str, since: datetime) -> int:
        result = await self._db.execute(
            select(func.count())
            .select_from(InteractiveCall)
            .where(InteractiveCall.requested_by == requested_by, InteractiveCall.created_at >= since)
        )
        return result.scalar_one()

    async def take_next(self, preannotator_id: uuid.UUID) -> InteractiveCall | None:
        """The oldest call that waits for this preannotator and whose person still waits. Two askers never get the
        same one."""
        result = await self._db.execute(
            select(InteractiveCall)
            .where(
                InteractiveCall.preannotator_id == preannotator_id,
                InteractiveCall.status == CALL_PENDING,
                InteractiveCall.expires_at > func.now(),
            )
            .order_by(InteractiveCall.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        call = result.scalar_one_or_none()
        if call is not None:
            call.status = CALL_TAKEN
        return call

    async def waiting(self, preannotator_id: uuid.UUID) -> int:
        result = await self._db.execute(
            select(func.count())
            .select_from(InteractiveCall)
            .where(InteractiveCall.preannotator_id == preannotator_id, InteractiveCall.status == CALL_PENDING)
        )
        return result.scalar_one()
