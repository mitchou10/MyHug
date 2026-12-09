import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.config import settings
from app.routers.deps import ActorDep, TrainerServiceDep, TrainingServiceDep
from app.schemas.trainer import TrainerIn, TrainerOut
from app.schemas.training import HeartbeatOut, TrainingClaimOut, TrainingFailIn, TrainingProgressIn, TrainingProgressOut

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
    description="To send every half minute or so: after a few missed ones the trainer is offline. It also keeps the "
    "jobs it is working on under its lease, and `stop` lists the ones a person stopped: stop them cleanly. Refused "
    "(409) for one that left: register it again.",
)
async def heartbeat(owner: str, name: str, actor: ActorDep, queue: TrainingServiceDep) -> HeartbeatOut:
    view, beat = await queue.heartbeat(actor, owner, name)
    return HeartbeatOut.with_beat(TrainerOut.of(view), beat)


@router.delete(
    "/{owner}/{name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave: I am gone (doing it again changes nothing)",
    description="It is offline from now and stays listed, so that the models it trained keep its name.",
)
async def leave(owner: str, name: str, actor: ActorDep, service: TrainerServiceDep) -> Response:
    await service.leave(actor, owner, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{owner}/{name}/claim",
    summary="Take the next training job",
    description="Only for its owner; asking is a sign of life. Gives the oldest job waiting for this trainer, under a "
    "**lease** that its heartbeats renew: if it stops answering the job goes back to the queue, a few times. Without "
    "work (or when it already holds as many jobs as it said it takes), `lease` is null: ask again a little later.",
)
async def claim(owner: str, name: str, actor: ActorDep, queue: TrainingServiceDep) -> TrainingClaimOut:
    return TrainingClaimOut.of(await queue.claim(actor, owner, name))


@router.post(
    "/{owner}/{name}/jobs/{job_id}/progress",
    summary="Say how the training goes",
    description="A step, metrics as the trainer measures them (shown as **declared by the trainer**: the platform "
    "measured none of it) and a few lines of log; it keeps the lease. `stop` is true when a person stopped the job: "
    "stop cleanly. 409 when the lease ended and the job went elsewhere. 413 when what is sent is too big.",
)
async def progress(
    owner: str, name: str, job_id: uuid.UUID, data: TrainingProgressIn, actor: ActorDep, queue: TrainingServiceDep
) -> TrainingProgressOut:
    if len(data.model_dump_json()) > settings.TRAINING_MAX_PROGRESS_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "This is too big: send less of the log at once")
    stop = await queue.progress(
        actor, owner, name, job_id, data.lease, step=data.step, metrics=data.metrics, log=data.log
    )
    return TrainingProgressOut(stop=stop)


@router.post(
    "/{owner}/{name}/jobs/{job_id}/fail",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Say that it could not do the job",
    description="The job fails with this reason, and the lease is released. Doing it again changes nothing.",
)
async def fail(
    owner: str, name: str, job_id: uuid.UUID, data: TrainingFailIn, actor: ActorDep, queue: TrainingServiceDep
) -> Response:
    await queue.fail(actor, owner, name, job_id, data.lease, data.reason)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
