import uuid
from datetime import datetime

from sqlalchemy import func, select, update

from app.models import ModelCall
from app.models.model_call import DONE, FAILED, QUEUED, RUNNING
from app.repositories.base import Repository


class ModelCallRepository(Repository):
    def add(self, call: ModelCall) -> None:
        self._db.add(call)

    async def now(self) -> datetime:
        return (await self._db.execute(select(func.now()))).scalar_one()

    async def get(self, model_id: uuid.UUID, call_id: uuid.UUID) -> ModelCall | None:
        result = await self._db.execute(
            select(ModelCall).where(ModelCall.id == call_id, ModelCall.model_id == model_id)
        )
        return result.scalar_one_or_none()

    async def reload(self, call: ModelCall) -> None:
        """What a runtime wrote since: the call as the database has it now."""
        await self._db.refresh(call)

    async def waiting(self, model_id: uuid.UUID) -> int:
        result = await self._db.execute(
            select(func.count())
            .select_from(ModelCall)
            .where(ModelCall.model_id == model_id, ModelCall.status == QUEUED)
        )
        return result.scalar_one()

    async def held_by(self, runtime_id: uuid.UUID) -> int:
        result = await self._db.execute(
            select(func.count())
            .select_from(ModelCall)
            .where(ModelCall.runtime_id == runtime_id, ModelCall.status == RUNNING)
        )
        return result.scalar_one()

    async def calls_since(self, requested_by: str, since: datetime) -> int:
        result = await self._db.execute(
            select(func.count())
            .select_from(ModelCall)
            .where(ModelCall.requested_by == requested_by, ModelCall.created_at >= since)
        )
        return result.scalar_one()

    async def end_leases(self, model_id: uuid.UUID | None, tries: int, queue_seconds: int) -> int:
        """What nobody is working on any more: a call whose lease ended goes back to the queue, or fails when it had its
        tries; a call that waited too long fails. Of one model, or of all (the sweep)."""
        scope = [] if model_id is None else [ModelCall.model_id == model_id]
        now = func.now()
        gone = ModelCall.status == RUNNING, ModelCall.lease_expires_at < now
        failed = await self._db.execute(
            update(ModelCall)
            .where(*scope, *gone, ModelCall.tries >= tries)
            .values(status=FAILED, error="No runtime answered in time", finished_at=now, runtime_id=None)
        )
        again = await self._db.execute(
            update(ModelCall)
            .where(*scope, *gone, ModelCall.tries < tries)
            .values(status=QUEUED, runtime_id=None, lease_expires_at=None)
        )
        stale = await self._db.execute(
            update(ModelCall)
            .where(
                *scope,
                ModelCall.status == QUEUED,
                ModelCall.created_at < now - func.make_interval(0, 0, 0, 0, 0, 0, queue_seconds),
            )
            .values(status=FAILED, error="No runtime took the call in time", finished_at=now)
        )
        return failed.rowcount + again.rowcount + stale.rowcount  # ty: ignore[missing-attribute]

    async def take(
        self,
        model_id: uuid.UUID,
        runtime_id: uuid.UUID,
        numbers: list[int],
        max_input_bytes: int | None,
        limit: int,
        lease_seconds: int,
    ) -> list[ModelCall]:
        """The oldest calls that wait for a version this runtime serves, that it can take (the size of the input). Two
        runtimes never get the same one."""
        if not numbers or limit < 1:
            return []
        query = (
            select(ModelCall)
            .where(ModelCall.model_id == model_id, ModelCall.status == QUEUED, ModelCall.version_number.in_(numbers))
            .order_by(ModelCall.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        if max_input_bytes is not None:
            query = query.where(ModelCall.input_bytes <= max_input_bytes)
        found = list((await self._db.execute(query)).scalars())
        now = await self.now()
        for call in found:
            call.status, call.runtime_id, call.tries = RUNNING, runtime_id, call.tries + 1
            call.started_at = now
            call.lease_expires_at = now + _seconds(lease_seconds)
        return found

    async def taken_by(self, model_id: uuid.UUID) -> dict[uuid.UUID, int]:
        """How many calls each runtime of the model has taken (one taken back after its lease is not counted for it)."""
        rows = await self._db.execute(
            select(ModelCall.runtime_id, func.count())
            .where(ModelCall.model_id == model_id, ModelCall.runtime_id.is_not(None))
            .group_by(ModelCall.runtime_id)
        )
        return {runtime_id: count for runtime_id, count in rows.all() if runtime_id is not None}

    async def renew(self, runtime_id: uuid.UUID, lease_seconds: int) -> None:
        """The runtime is there: the calls it holds keep their lease."""
        await self._db.execute(
            update(ModelCall)
            .where(ModelCall.runtime_id == runtime_id, ModelCall.status == RUNNING)
            .values(lease_expires_at=func.now() + func.make_interval(0, 0, 0, 0, 0, 0, lease_seconds))
        )

    async def forget(self, keep_seconds: int) -> int:
        """Empties the input and the output of the calls whose result is no longer kept. The row stays."""
        result = await self._db.execute(
            update(ModelCall)
            .where(
                ModelCall.status.in_((DONE, FAILED)),
                ModelCall.finished_at < func.now() - func.make_interval(0, 0, 0, 0, 0, 0, keep_seconds),
                (ModelCall.input.is_not(None)) | (ModelCall.output.is_not(None)),
            )
            .values(input=None, output=None)
        )
        return result.rowcount  # ty: ignore[missing-attribute]


def _seconds(n: int):
    from datetime import timedelta

    return timedelta(seconds=n)
