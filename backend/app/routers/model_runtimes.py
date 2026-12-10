import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.routers.deps import ActorDep, ModelCallServiceDep, ModelRuntimeServiceDep
from app.schemas.model import AnswerIn, ClaimedCallOut, ClaimOut, FailIn
from app.schemas.model_runtime import RuntimeIn, RuntimeOut

router = APIRouter(prefix="/api/models/{owner}/{name}/runtimes", tags=["model runtimes"])

Runtime = Annotated[str, Path(min_length=1, max_length=100)]


@router.get(
    "",
    summary="The runtimes of a model, with whether they are there",
    description="With `online`, only those that are (or are not) there: one that left stays listed, as offline. What "
    "a runtime runs on and its limits are for the people who can edit the model. What a runtime says of itself (its "
    "versions, hardware, code version) is what its program declared: the platform checks none of it.",
)
async def list_runtimes(
    owner: str,
    name: str,
    actor: ActorDep,
    service: ModelRuntimeServiceDep,
    online: Annotated[bool | None, Query()] = None,
) -> list[RuntimeOut]:
    return [RuntimeOut.of(v) for v in await service.runtimes(actor, owner, name, online=online)]


@router.put(
    "/{runtime}",
    summary="Register: say that I am here and which versions I serve",
    description="Only for the people who can edit the model, or anybody who can read it when the model lets programs "
    "of other people serve it (`allow_external_runtimes`, off by default). The same call twice changes nothing; a call "
    "after a change replaces what it said, and brings back one that had left. A version that does not exist is "
    "refused.",
)
async def register(
    owner: str, name: str, runtime: Runtime, data: RuntimeIn, actor: ActorDep, service: ModelRuntimeServiceDep
) -> RuntimeOut:
    return RuntimeOut.of(await service.register(actor, owner, name, runtime, data.to_input()))


@router.get("/{runtime}", summary="One runtime")
async def get_runtime(
    owner: str, name: str, runtime: Runtime, actor: ActorDep, service: ModelRuntimeServiceDep
) -> RuntimeOut:
    return RuntimeOut.of(await service.get(actor, owner, name, runtime))


@router.post(
    "/{runtime}/heartbeat",
    summary="Say that I am still there",
    description="To send every half minute or so: after a few missed ones the runtime is offline. Only for the one "
    "that registered it. Refused (409) for one that left: register it again.",
)
async def heartbeat(
    owner: str, name: str, runtime: Runtime, actor: ActorDep, service: ModelRuntimeServiceDep
) -> RuntimeOut:
    return RuntimeOut.of(await service.heartbeat(actor, owner, name, runtime))


@router.delete(
    "/{runtime}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave: I am gone (doing it again changes nothing)",
    description="It is offline from now and stays listed.",
)
async def leave(owner: str, name: str, runtime: Runtime, actor: ActorDep, service: ModelRuntimeServiceDep) -> Response:
    await service.leave(actor, owner, name, runtime)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- the calls a runtime takes


@router.post(
    "/{runtime}/calls/claim",
    summary="Take the next calls: the oldest that wait for a version I serve",
    description="Only for the one that registered it; asking is a sign of life. Held open a few seconds when the queue "
    "is empty (then `calls` is empty: ask again). It gives at most what the runtime said it takes at once, each under "
    "a **lease** that its heartbeats renew: if it stops answering the call goes back to the queue, a few times, then "
    "it fails with a reason the caller reads. A runtime only takes the versions it said it serves.",
)
async def claim_calls(
    owner: str, name: str, runtime: Runtime, actor: ActorDep, service: ModelCallServiceDep
) -> ClaimOut:
    found = await service.claim(actor, owner, name, runtime)
    return ClaimOut(
        calls=[
            ClaimedCallOut(
                id=c.id, version=c.version, input=c.input, params=c.params, lease_expires_at=c.lease_expires_at
            )
            for c in found
        ]
    )


@router.post(
    "/{runtime}/calls/{call_id}/result",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Answer a call I hold",
    description="The answer is checked against the output of the contract of the version: one that does not follow it "
    "fails the call (the caller reads why, and never gets it) and is refused with 422. 404: it is not a call this "
    "runtime holds (already answered, or taken back after its lease ended).",
)
async def answer_call(
    owner: str,
    name: str,
    runtime: Runtime,
    call_id: uuid.UUID,
    data: AnswerIn,
    actor: ActorDep,
    service: ModelCallServiceDep,
) -> Response:
    await service.result(actor, owner, name, runtime, call_id, data.output)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{runtime}/calls/{call_id}/fail",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Say why a call I hold cannot be answered",
)
async def fail_call(
    owner: str,
    name: str,
    runtime: Runtime,
    call_id: uuid.UUID,
    data: FailIn,
    actor: ActorDep,
    service: ModelCallServiceDep,
) -> Response:
    await service.fail(actor, owner, name, runtime, call_id, data.error)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
