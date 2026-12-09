import re
from dataclasses import dataclass
from datetime import UTC, datetime

from app.models import ModelAlias, ModelAliasMove
from app.models.model_alias import LATEST, REMOVED, SET
from app.models.model_version import READY
from app.repositories.model_aliases import ModelAliasRepository
from app.repositories.model_versions import ModelVersionRepository
from app.services.actor import Actor
from app.services.errors import AliasNotFound, InvalidAlias, ModelVersionNotFound, VersionNotReady
from app.services.model_access import ModelAccess

NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,49}$")
MAX_ALIASES = 50
MOVES_MAX = 200


@dataclass(frozen=True)
class AliasView:
    name: str
    version: int
    # `latest` is the highest number, kept by the platform: nobody moves it.
    automatic: bool
    set_by_username: str | None
    set_at: datetime | None


class ModelAliasService:
    """The aliases of a model: a name that points to a version, so that a client does not move when the alias does."""

    def __init__(self, access: ModelAccess, aliases: ModelAliasRepository, versions: ModelVersionRepository) -> None:
        self._access = access
        self._aliases = aliases
        self._versions = versions

    async def aliases(self, actor: Actor, owner: str, name: str) -> list[AliasView]:
        model, _ = await self._access.get_readable(actor, owner, name)
        views = [
            AliasView(alias.name, number, False, alias.set_by_username, alias.set_at)
            for alias, number in await self._aliases.of_model(model.id)
        ]
        if latest := await self._versions.latest(model.id):
            views.insert(0, AliasView(LATEST, latest.number, True, None, None))
        return views

    async def moves(
        self, actor: Actor, owner: str, name: str, *, alias: str | None, limit: int
    ) -> list[ModelAliasMove]:
        model, _ = await self._access.get_readable(actor, owner, name)
        return await self._aliases.moves(model.id, alias=alias, limit=min(limit, MOVES_MAX))

    async def set(self, actor: Actor, owner: str, name: str, alias: str, version: int | str) -> AliasView:
        """Points an alias to a version, or moves it there. The version can be named by a number or by another alias."""
        model = await self._access.get_editable(actor, owner, name)
        if alias == LATEST:
            raise InvalidAlias("`latest` is kept by the platform: it is the highest number, and it cannot be moved")
        if not NAME.match(alias) or alias.isdigit():
            raise InvalidAlias(
                "An alias is 1 to 50 lower case letters, digits or . _ -, "
                "and not a number (it would look like a version)"
            )
        target = await self._versions.resolve(model.id, version)
        if target is None:
            raise ModelVersionNotFound
        if target.status != READY:
            raise VersionNotReady(f"Version {target.number} is {target.status}: only a ready version can be pointed to")
        now = datetime.now(UTC)
        current = await self._aliases.get(model.id, alias)
        if current is None:
            if len(await self._aliases.of_model(model.id)) >= MAX_ALIASES:
                raise InvalidAlias(f"A model has at most {MAX_ALIASES} aliases")
            row = ModelAlias(
                model_id=model.id,
                name=alias,
                version_id=target.id,
                set_by=actor.user_id,
                set_by_username=actor.username,
                set_at=now,
            )
            self._aliases.add(row)
            before = None
        else:
            row, before = current[0], current[1]
            if before == target.number:  # already there: nothing moved, nothing to remember
                return AliasView(alias, target.number, False, row.set_by_username, row.set_at)
            row.version_id = target.id
            row.set_by, row.set_by_username, row.set_at = actor.user_id, actor.username, now
        self._aliases.record(
            ModelAliasMove(
                model_id=model.id,
                alias=alias,
                action=SET,
                from_version=before,
                to_version=target.number,
                moved_by=actor.user_id,
                moved_by_username=actor.username,
                moved_at=now,
            )
        )
        await self._aliases.commit()
        return AliasView(alias, target.number, False, row.set_by_username, row.set_at)

    async def delete(self, actor: Actor, owner: str, name: str, alias: str) -> None:
        model = await self._access.get_editable(actor, owner, name)
        if alias == LATEST:
            raise InvalidAlias("`latest` is kept by the platform and cannot be removed")
        current = await self._aliases.get(model.id, alias)
        if current is None:
            raise AliasNotFound
        row, number = current
        await self._aliases.delete(row)
        self._aliases.record(
            ModelAliasMove(
                model_id=model.id,
                alias=alias,
                action=REMOVED,
                from_version=number,
                to_version=None,
                moved_by=actor.user_id,
                moved_by_username=actor.username,
                moved_at=datetime.now(UTC),
            )
        )
        await self._aliases.commit()
