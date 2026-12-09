from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.routers.deps import ActorDep, ModelRuntimeServiceDep
from app.schemas.model_runtime import RuntimeIn, RuntimeOut

router = APIRouter(prefix="/api/models/{owner}/{name}/runtimes", tags=["model runtimes"])

Runtime = Annotated[str, Path(min_length=1, max_length=100)]


@router.get(
    "",
    summary="The runtimes of a model, with whether they are there",
    description="With `online`, only those that are (or are not) there: one that left stays listed, as offline. What "
    "a runtime runs on and its limits are for the people who can edit the model.",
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
    description="Only for the people who can edit the model. The same call twice changes nothing; a call after a "
    "change replaces what it said, and brings back one that had left. A version that does not exist is refused.",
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
