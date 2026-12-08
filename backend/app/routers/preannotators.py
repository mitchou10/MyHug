from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.routers.deps import ActorDep, PreannotatorServiceDep
from app.schemas.preannotator import PreannotatorIn, PreannotatorOut

router = APIRouter(prefix="/api/preannotators", tags=["preannotation"])


@router.get(
    "",
    summary="The preannotators I can use, with whether they are there",
    description="Mine; and, with `dataset` (one that I can edit), the ones others share that can read its data. "
    "`task_type` keeps those that answer that kind of task, `online` those that are (or are not) there: one that "
    "stopped is still listed, as offline.",
)
async def list_preannotators(
    actor: ActorDep,
    service: PreannotatorServiceDep,
    task_type: Annotated[str | None, Query(max_length=30)] = None,
    dataset: Annotated[str | None, Query(max_length=300, pattern=r"^[^/]+/[^/]+$", description="`owner/name`")] = None,
    online: Annotated[bool | None, Query()] = None,
) -> list[PreannotatorOut]:
    named = (dataset.split("/")[0], dataset.split("/")[1]) if dataset else None
    found = await service.list(actor, task_type=task_type, dataset=named, online=online)
    return [PreannotatorOut.of(view) for view in found]


@router.put(
    "/{owner}/{name}",
    summary="Register: say that I am here and what I can do",
    description="Only for its owner. The same call twice changes nothing; a call after a change replaces what it "
    "said, and brings back one that had left. The kinds of task are checked against the ones the platform has.",
)
async def register(
    owner: str, name: str, data: PreannotatorIn, actor: ActorDep, service: PreannotatorServiceDep
) -> PreannotatorOut:
    return PreannotatorOut.of(await service.register(actor, owner, name, data.to_input()))


@router.get("/{owner}/{name}", summary="One of my preannotators")
async def get_preannotator(owner: str, name: str, actor: ActorDep, service: PreannotatorServiceDep) -> PreannotatorOut:
    return PreannotatorOut.of(await service.get(actor, owner, name))


@router.post(
    "/{owner}/{name}/heartbeat",
    summary="Say that I am still there",
    description="To send every half minute or so: after a few missed ones the preannotator is offline. Refused "
    "(409) for one that left: register it again.",
)
async def heartbeat(owner: str, name: str, actor: ActorDep, service: PreannotatorServiceDep) -> PreannotatorOut:
    return PreannotatorOut.of(await service.heartbeat(actor, owner, name))


@router.delete(
    "/{owner}/{name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave: I am gone (doing it again changes nothing)",
    description="It is offline from now and stays listed, so that what people decided of its proposals keeps its name.",
)
async def leave(owner: str, name: str, actor: ActorDep, service: PreannotatorServiceDep) -> Response:
    await service.leave(actor, owner, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
