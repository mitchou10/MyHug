import uuid

from sqlalchemy import func, select

from app.models import ModelRuntime
from app.repositories.base import Repository


class ModelRuntimeRepository(Repository):
    async def get(self, model_id: uuid.UUID, name: str) -> ModelRuntime | None:
        result = await self._db.execute(
            select(ModelRuntime).where(ModelRuntime.model_id == model_id, ModelRuntime.name == name)
        )
        return result.scalar_one_or_none()

    async def of_model(self, model_id: uuid.UUID) -> list[ModelRuntime]:
        result = await self._db.execute(
            select(ModelRuntime).where(ModelRuntime.model_id == model_id).order_by(ModelRuntime.name)
        )
        return list(result.scalars())

    async def count(self, model_id: uuid.UUID) -> int:
        result = await self._db.execute(
            select(func.count()).select_from(ModelRuntime).where(ModelRuntime.model_id == model_id)
        )
        return result.scalar_one()

    def add(self, runtime: ModelRuntime) -> None:
        self._db.add(runtime)

    async def touch(self, runtime: ModelRuntime) -> None:
        """Says it is there: now. (The database clock, so that the beats of one program do not depend on the hosts.)"""
        runtime.last_seen_at = (await self._db.execute(select(func.now()))).scalar_one()
