"""The runtimes of a model: programs that serve it and say, by themselves, that they are there. The same rules as the
trainers and the preannotators (see `registry`): they register (the same call twice changes nothing), say from time to
time that they are still there, and leave. Whether one is online is worked out from its last sign of life.

The platform runs no inference: a runtime says which versions it serves, and a call goes to one that is online and
serves the version asked for (see the queue of calls)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.config import settings
from app.models import ModelRuntime
from app.models.model_alias import LATEST
from app.repositories.model_calls import ModelCallRepository
from app.repositories.model_runtimes import ModelRuntimeRepository
from app.repositories.model_versions import ModelVersionRepository
from app.services.actor import Actor
from app.services.errors import (
    InvalidRuntime,
    InvalidTrainer,
    NotAllowed,
    RuntimeLeft,
    RuntimeNotFound,
    TooManyRuntimes,
)
from app.services.model_access import EDITORS, ModelAccess
from app.services.registry import NAME, is_alive
from app.services.trainers import HardwareInput, _hardware

MAX_VERSIONS = 50
MAX_CALLS = 1000
MAX_INPUT_BYTES = 2**31 - 1


@dataclass(frozen=True)
class RuntimeInput:
    # Numbers, or `latest`.
    versions: list[int | str] = field(default_factory=lambda: [LATEST])
    hardware: HardwareInput = field(default_factory=HardwareInput)
    max_calls: int = 1
    max_input_bytes: int | None = None
    code_version: str = ""


@dataclass(frozen=True)
class RuntimeView:
    runtime: ModelRuntime
    online: bool
    # Whether the person may see what it runs on and its limits (the people who can edit the model).
    detail: bool
    # The numbers of the versions it serves now (`latest` worked out, a version that is gone left out).
    serves: list[int]
    # How many calls it has taken.
    calls: int = 0


def is_online(runtime: ModelRuntime, now: datetime | None = None) -> bool:
    return is_alive(
        runtime.last_seen_at, runtime.left_at, now or datetime.now(UTC), settings.TRAINER_ONLINE_AFTER_SECONDS
    )


def served_numbers(refs: list[Any], existing: set[int], latest: int | None) -> list[int]:
    """The versions a runtime serves, as numbers: `latest` is the highest number now, a version that was deleted is not
    served any more."""
    found = {latest if ref == LATEST else ref for ref in refs}
    return sorted(n for n in found if isinstance(n, int) and n in existing)


class ModelRuntimeService:
    def __init__(
        self,
        access: ModelAccess,
        runtimes: ModelRuntimeRepository,
        versions: ModelVersionRepository,
        calls: ModelCallRepository | None = None,
    ) -> None:
        self._calls = calls
        self._access = access
        self._runtimes = runtimes
        self._versions = versions

    async def _view(self, model_id, runtime: ModelRuntime, detail: bool) -> RuntimeView:
        numbers = {v.number for v in await self._versions.history(model_id)}
        taken = await self._calls.taken_by(model_id) if self._calls is not None and detail else {}
        return RuntimeView(
            runtime,
            is_online(runtime),
            detail,
            served_numbers(runtime.versions, numbers, max(numbers, default=None)),
            taken.get(runtime.id, 0),
        )

    async def _checked(self, model_id, name: str, data: RuntimeInput) -> dict[str, Any]:
        if not NAME.match(name):
            raise InvalidRuntime("A name is lower case letters, digits, . _ and -, from 1 to 100 characters")
        refs = list(dict.fromkeys(data.versions))
        if not 1 <= len(refs) <= MAX_VERSIONS:
            raise InvalidRuntime(f"A runtime serves from 1 to {MAX_VERSIONS} versions: numbers, or `latest`")
        existing = {v.number for v in await self._versions.history(model_id)}
        for ref in refs:
            if ref != LATEST and (isinstance(ref, bool) or not isinstance(ref, int) or ref not in existing):
                raise InvalidRuntime(f"Version {ref} does not exist: say a number of this model, or `latest`")
        if not 1 <= data.max_calls <= MAX_CALLS:
            raise InvalidRuntime(f"A runtime takes from 1 to {MAX_CALLS} calls at once")
        if data.max_input_bytes is not None and not 1 <= data.max_input_bytes <= MAX_INPUT_BYTES:
            raise InvalidRuntime(f"The largest input is from 1 to {MAX_INPUT_BYTES} bytes")
        if len(data.code_version) > 100:
            raise InvalidRuntime("A version of its code has at most 100 characters")
        try:
            hardware = _hardware(data.hardware)
        except InvalidTrainer as error:
            raise InvalidRuntime(str(error).replace("trainer", "runtime")) from None
        return {
            "versions": refs,
            "hardware": hardware,
            "max_calls": data.max_calls,
            "max_input_bytes": data.max_input_bytes,
            "code_version": data.code_version.strip(),
        }

    async def _own(self, actor: Actor, owner: str, name: str, runtime: str):
        """The model the person edits, and their own runtime of it. Somebody else's looks like it does not exist."""
        model = await self._access.get_runnable(actor, owner, name)
        found = await self._runtimes.get(model.id, runtime)
        if found is None or found.owner_id != actor.user_id:
            raise RuntimeNotFound
        return model, found

    async def register(self, actor: Actor, owner: str, name: str, runtime: str, data: RuntimeInput) -> RuntimeView:
        """Says: here I am, and I serve these versions. The same call twice changes nothing; a call after a change
        replaces what it said, and brings back one that had left."""
        model = await self._access.get_runnable(actor, owner, name)
        values = await self._checked(model.id, runtime, data)
        found = await self._runtimes.get(model.id, runtime)
        if found is not None and found.owner_id != actor.user_id:
            raise NotAllowed  # somebody else registered this name
        if found is None:
            if await self._runtimes.count(model.id) >= settings.MODEL_RUNTIMES_MAX:
                raise TooManyRuntimes(f"A model has at most {settings.MODEL_RUNTIMES_MAX} runtimes")
            found = ModelRuntime(
                model_id=model.id, name=runtime, owner_id=actor.user_id, owner=actor.username.lower(), **values
            )
            self._runtimes.add(found)
        else:
            for key, value in values.items():
                setattr(found, key, value)
            found.left_at = None
        await self._runtimes.flush()
        await self._runtimes.touch(found)
        await self._runtimes.commit()
        return await self._view(model.id, found, True)

    async def heartbeat(self, actor: Actor, owner: str, name: str, runtime: str) -> RuntimeView:
        model, found = await self._own(actor, owner, name, runtime)
        if found.left_at is not None:
            raise RuntimeLeft
        await self._runtimes.touch(found)
        if self._calls is not None:  # the calls it holds keep their lease: it is there
            await self._calls.renew(found.id, settings.MODEL_CALL_LEASE_SECONDS)
        await self._runtimes.commit()
        return await self._view(model.id, found, True)

    async def leave(self, actor: Actor, owner: str, name: str, runtime: str) -> None:
        """Says it goes away: it is offline now, and stays listed. Doing it again changes nothing."""
        _, found = await self._own(actor, owner, name, runtime)
        if found.left_at is None:
            found.left_at = datetime.now(UTC)
            await self._runtimes.commit()

    async def runtimes(self, actor: Actor, owner: str, name: str, *, online: bool | None = None) -> list[RuntimeView]:
        model, role = await self._access.get_readable(actor, owner, name)
        detail = role in EDITORS
        views = [await self._view(model.id, r, detail) for r in await self._runtimes.of_model(model.id)]
        return [v for v in views if online is None or v.online == online]

    async def get(self, actor: Actor, owner: str, name: str, runtime: str) -> RuntimeView:
        model, role = await self._access.get_readable(actor, owner, name)
        found = await self._runtimes.get(model.id, runtime)
        if found is None:
            raise RuntimeNotFound
        return await self._view(model.id, found, role in EDITORS)
