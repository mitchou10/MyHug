import uuid

from sqlalchemy import delete, select

from app.models import ModelAlias, ModelAliasMove
from app.repositories.base import Repository


class ModelAliasRepository(Repository):
    async def of_model(self, model_id: uuid.UUID) -> list[tuple[ModelAlias, int]]:
        """The aliases of a model, with the number of the version each points to."""
        from app.models import ModelVersion

        result = await self._db.execute(
            select(ModelAlias, ModelVersion.number)
            .join(ModelVersion, ModelVersion.id == ModelAlias.version_id)
            .where(ModelAlias.model_id == model_id)
            .order_by(ModelAlias.name)
        )
        return [(alias, number) for alias, number in result.all()]

    async def get(self, model_id: uuid.UUID, name: str) -> tuple[ModelAlias, int] | None:
        found = [pair for pair in await self.of_model(model_id) if pair[0].name == name]
        return found[0] if found else None

    async def pointing_to(self, version_id: uuid.UUID) -> list[str]:
        result = await self._db.execute(
            select(ModelAlias.name).where(ModelAlias.version_id == version_id).order_by(ModelAlias.name)
        )
        return list(result.scalars())

    def add(self, alias: ModelAlias) -> None:
        self._db.add(alias)

    def record(self, move: ModelAliasMove) -> None:
        self._db.add(move)

    async def delete(self, alias: ModelAlias) -> None:
        await self._db.execute(delete(ModelAlias).where(ModelAlias.id == alias.id))

    async def moves(self, model_id: uuid.UUID, *, alias: str | None, limit: int) -> list[ModelAliasMove]:
        query = select(ModelAliasMove).where(ModelAliasMove.model_id == model_id)
        if alias is not None:
            query = query.where(ModelAliasMove.alias == alias)
        result = await self._db.execute(query.order_by(ModelAliasMove.moved_at.desc()).limit(limit))
        return list(result.scalars())
