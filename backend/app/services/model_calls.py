"""The calls to a model: an input waits in a queue until a runtime that serves the version takes it under a lease, and
answers. The platform runs no inference; it checks the input against the contract of the version before anything is
queued, passes the call, checks the answer against what the version says it gives, and tells the caller.

The runtimes come to the platform (pull), so a call waits in the database and the person's request waits for it under a
short deadline: past it, the caller gets the id of the call and comes back for it. The wait is the one of the
interactive calls of the preannotators."""

import asyncio
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import settings
from app.models import Model, ModelCall, ModelRuntime
from app.models.model_call import DONE, FAILED, QUEUED, RUNNING
from app.models.model_version import READY
from app.repositories.model_calls import ModelCallRepository
from app.repositories.model_runtimes import ModelRuntimeRepository
from app.repositories.model_versions import ModelVersionRepository
from app.services.actor import Actor
from app.services.errors import (
    InputTooLarge,
    InvalidAnswer,
    ModelCallFailed,
    ModelCallNotFound,
    ModelOffline,
    ModelVersionNotFound,
    RuntimeLeft,
    RuntimeNotFound,
    TooManyRequests,
    VersionNotReady,
)
from app.services.model_access import EDITORS, ModelAccess
from app.services.model_call_values import check_answer, check_input, check_params
from app.services.model_runtimes import is_online, served_numbers

POLL_SECONDS = 0.1


@dataclass(frozen=True)
class CallView:
    call: ModelCall
    # Whether the person may read the input of the call (who asked, and the people who can edit the model).
    detail: bool = True


@dataclass(frozen=True)
class ClaimedCall:
    id: uuid.UUID
    version: int
    input: Any
    params: dict[str, Any]
    lease_expires_at: datetime


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False).encode())


def _elapsed_ms(start: datetime | None, end: datetime) -> int | None:
    return None if start is None else max(0, round((end - start).total_seconds() * 1000))


class ModelCallService:
    def __init__(
        self,
        access: ModelAccess,
        calls: ModelCallRepository,
        runtimes: ModelRuntimeRepository,
        versions: ModelVersionRepository,
    ) -> None:
        self._access = access
        self._calls = calls
        self._runtimes = runtimes
        self._versions = versions

    # ---- the person

    async def online(self, model_id: uuid.UUID) -> list[ModelRuntime]:
        """The runtimes of the model that are there."""
        return [r for r in await self._runtimes.of_model(model_id) if is_online(r)]

    async def has_runtimes(self, model_id: uuid.UUID) -> bool:
        return await self._runtimes.count(model_id) > 0

    async def ask(
        self,
        actor: Actor,
        model: Model,
        value: Any,
        params: dict[str, Any],
        ref: int | str | None,
        wait: float | None,
    ) -> CallView:
        """Puts a call in the queue and waits for its answer, up to `wait` seconds. Gives the call: done, or not yet
        (the caller comes back for it). Raises ModelOffline when no runtime that is there serves the version, what the
        contract refuses (InputRejected), TooManyRequests, and ModelCallFailed when the call ended in failure."""
        version = await self._versions.resolve(model.id, ref)
        if version is None:
            raise ModelVersionNotFound
        if version.status != READY:
            raise VersionNotReady
        existing = {v.number for v in await self._versions.history(model.id)}
        latest = max(existing, default=None)
        serving = [
            r for r in await self.online(model.id) if version.number in served_numbers(r.versions, existing, latest)
        ]
        if not serving:
            raise ModelOffline(f"This model is not there: no program that is online serves version {version.number}")
        checked = check_input(version.contract, value)
        given = check_params(version.contract, params)
        size = _size(checked)
        if not any(r.max_input_bytes is None or r.max_input_bytes >= size for r in serving):
            raise InputTooLarge("This input is larger than any program that serves this version takes")
        await self._calls.end_leases(model.id, settings.MODEL_CALL_MAX_TRIES, settings.MODEL_CALL_QUEUE_SECONDS)
        await self._calls.forget(settings.MODEL_CALL_KEEP_SECONDS)
        if await self._calls.waiting(model.id) >= settings.MODEL_CALL_QUEUE_MAX:
            raise TooManyRequests("Too many calls are waiting for this model: try again in a moment", retry_after=5)
        call = ModelCall(
            model_id=model.id,
            version_number=version.number,
            requested_by=actor.user_id,
            requested_by_username=actor.username,
            input=checked,
            params=given,
            input_bytes=size,
        )
        self._calls.add(call)
        await self._calls.commit()
        seconds = (
            settings.MODEL_CALL_WAIT_SECONDS
            if wait is None
            else min(max(wait, 0.0), settings.MODEL_CALL_WAIT_MAX_SECONDS)
        )
        deadline = datetime.now(UTC) + timedelta(seconds=seconds)
        while True:
            await self._calls.end_leases(model.id, settings.MODEL_CALL_MAX_TRIES, settings.MODEL_CALL_QUEUE_SECONDS)
            await self._calls.reload(call)
            if call.status == FAILED:
                await self._calls.commit()
                raise ModelCallFailed(call.error or "The call failed")
            if call.status == DONE or datetime.now(UTC) >= deadline:
                break
            await self._calls.commit()  # ends the transaction: what a runtime writes is read at the next turn
            await asyncio.sleep(POLL_SECONDS)
        await self._calls.commit()
        return CallView(call)

    async def get(self, actor: Actor, owner: str, name: str, call_id: uuid.UUID) -> CallView:
        """A call, for the person who made it and for the people who can edit the model. Asking again after the result
        is no longer kept gives the call without its input and its output."""
        model, role = await self._access.get_readable(actor, owner, name)
        call = await self._calls.get(model.id, call_id)
        if call is None or not (call.requested_by == actor.user_id or role in EDITORS):
            raise ModelCallNotFound
        await self._calls.end_leases(model.id, settings.MODEL_CALL_MAX_TRIES, settings.MODEL_CALL_QUEUE_SECONDS)
        await self._calls.reload(call)
        await self._calls.commit()
        return CallView(call)

    # ---- the runtime

    async def _own(self, actor: Actor, owner: str, name: str, runtime: str) -> tuple[Model, ModelRuntime]:
        model = await self._access.get_runnable(actor, owner, name)
        found = await self._runtimes.get(model.id, runtime)
        if found is None or found.owner_id != actor.user_id:
            raise RuntimeNotFound
        if found.left_at is not None:
            raise RuntimeLeft
        return model, found

    async def claim(self, actor: Actor, owner: str, name: str, runtime: str) -> list[ClaimedCall]:
        """The next calls for a runtime, waiting a few seconds for one: an empty list when there is none. It gives at
        most what the runtime said it takes at once, under a lease that its heartbeats renew. Asking is a sign of
        life."""
        model, found = await self._own(actor, owner, name, runtime)
        stop = datetime.now(UTC) + timedelta(seconds=settings.MODEL_CALL_CLAIM_SECONDS)
        while True:
            await self._runtimes.touch(found)
            await self._calls.renew(found.id, settings.MODEL_CALL_LEASE_SECONDS)
            await self._calls.end_leases(model.id, settings.MODEL_CALL_MAX_TRIES, settings.MODEL_CALL_QUEUE_SECONDS)
            existing = {v.number for v in await self._versions.history(model.id)}
            numbers = served_numbers(found.versions, existing, max(existing, default=None))
            room = found.max_calls - await self._calls.held_by(found.id)
            taken = await self._calls.take(
                model.id, found.id, numbers, found.max_input_bytes, room, settings.MODEL_CALL_LEASE_SECONDS
            )
            await self._calls.commit()
            if taken:
                return [ClaimedCall(c.id, c.version_number, c.input, dict(c.params), c.lease_expires_at) for c in taken]  # ty: ignore[invalid-argument-type]
            if datetime.now(UTC) >= stop:
                return []
            await asyncio.sleep(POLL_SECONDS * 2)

    async def _held(self, actor: Actor, owner: str, name: str, runtime: str, call_id: uuid.UUID):
        model, found = await self._own(actor, owner, name, runtime)
        call = await self._calls.get(model.id, call_id)
        if call is None or call.runtime_id != found.id or call.status != RUNNING:
            raise ModelCallNotFound  # not its call, already answered, or taken back after its lease ended
        await self._runtimes.touch(found)
        return model, call

    async def result(
        self, actor: Actor, owner: str, name: str, runtime: str, call_id: uuid.UUID, output: Any
    ) -> ModelCall:
        """What a runtime made of a call it holds. An answer that does not follow what the version gives fails the call
        (with the reason, which the caller reads) and is not given to the caller; answering twice is refused."""
        model, call = await self._held(actor, owner, name, runtime, call_id)
        version = await self._versions.get(model.id, call.version_number)
        now = await self._calls.now()
        problem: str | None = None
        if _size(output) > settings.SERVING_MAX_RESPONSE_BYTES:
            problem = f"The answer is over {settings.SERVING_MAX_RESPONSE_BYTES // 1024**2} MiB"
        else:
            try:
                check_answer(version.contract if version else None, output)
            except InvalidAnswer as error:
                problem = str(error)
        call.finished_at, call.took_ms, call.ran_ms = (
            now,
            _elapsed_ms(call.created_at, now),
            _elapsed_ms(call.started_at, now),
        )
        call.lease_expires_at = None
        if problem is not None:
            call.status, call.error = FAILED, f"The answer does not follow the version: {problem}"[:500]
            await self._calls.commit()
            raise InvalidAnswer(problem)
        call.status, call.output = DONE, output
        await self._calls.commit()
        return call

    async def fail(self, actor: Actor, owner: str, name: str, runtime: str, call_id: uuid.UUID, error: str) -> None:
        """Why a runtime could not answer a call it holds. The caller reads it."""
        _, call = await self._held(actor, owner, name, runtime, call_id)
        now = await self._calls.now()
        call.status, call.error, call.finished_at = FAILED, error[:500], now
        call.took_ms, call.ran_ms, call.lease_expires_at = (
            _elapsed_ms(call.created_at, now),
            _elapsed_ms(call.started_at, now),
            None,
        )
        await self._calls.commit()

    async def sweep(self) -> int:
        """What nobody does any more, over all the models: leases that ended, calls that waited too long, results that
        are no longer kept."""
        count = await self._calls.end_leases(None, settings.MODEL_CALL_MAX_TRIES, settings.MODEL_CALL_QUEUE_SECONDS)
        count += await self._calls.forget(settings.MODEL_CALL_KEEP_SECONDS)
        await self._calls.commit()
        return count


__all__ = ["CallView", "ClaimedCall", "ModelCallService", "QUEUED"]
