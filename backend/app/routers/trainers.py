from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.routers.deps import ActorDep, TrainerServiceDep
from app.schemas.trainer import TrainerIn, TrainerOut

router = APIRouter(prefix="/api/trainers", tags=["training"])


@router.get(
    "",
    summary="The trainers I can use, with whether they are there",
    description="Mine; and, with `dataset` (one that I can edit), the ones others share that can read its data. "
    "`task_type` keeps those that train that kind of task, `online` those that are (or are not) there: one that "
    "stopped is still listed, as offline.",
)
async def list_trainers(
    actor: ActorDep,
    service: TrainerServiceDep,
    task_type: Annotated[str | None, Query(max_length=30)] = None,
    dataset: Annotated[str | None, Query(max_length=300, pattern=r"^[^/]+/[^/]+$", description="`owner/name`")] = None,
    online: Annotated[bool | None, Query()] = None,
) -> list[TrainerOut]:
    named = (dataset.split("/")[0], dataset.split("/")[1]) if dataset else None
    found = await service.list(actor, task_type=task_type, dataset=named, online=online)
    return [TrainerOut.of(view) for view in found]


@router.put(
    "/{owner}/{name}",
    summary="Register: say that I am here and what I can train",
    description="Only for its owner. The same call twice changes nothing; a call after a change replaces what it "
    "said, and brings back one that had left. The kinds of task are checked against the ones the platform has.",
)
async def register(owner: str, name: str, data: TrainerIn, actor: ActorDep, service: TrainerServiceDep) -> TrainerOut:
    return TrainerOut.of(await service.register(actor, owner, name, data.to_input()))


@router.get("/{owner}/{name}", summary="One of my trainers")
async def get_trainer(owner: str, name: str, actor: ActorDep, service: TrainerServiceDep) -> TrainerOut:
    return TrainerOut.of(await service.get(actor, owner, name))


@router.post(
    "/{owner}/{name}/heartbeat",
    summary="Say that I am still there",
    description="To send every half minute or so: after a few missed ones the trainer is offline. Refused (409) for "
    "one that left: register it again.",
)
async def heartbeat(owner: str, name: str, actor: ActorDep, service: TrainerServiceDep) -> TrainerOut:
    return TrainerOut.of(await service.heartbeat(actor, owner, name))


@router.delete(
    "/{owner}/{name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave: I am gone (doing it again changes nothing)",
    description="It is offline from now and stays listed, so that the models it trained keep its name.",
)
async def leave(owner: str, name: str, actor: ActorDep, service: TrainerServiceDep) -> Response:
    await service.leave(actor, owner, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
