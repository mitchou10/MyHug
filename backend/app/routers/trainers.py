import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.config import settings
from app.routers.deps import ActorDep, TrainerServiceDep, TrainingResultServiceDep, TrainingServiceDep
from app.schemas.dataset import PartsOut, SignedPartOut, UploadOut
from app.schemas.trainer import TrainerIn, TrainerOut
from app.schemas.training import (
    HeartbeatOut,
    TrainingClaimOut,
    TrainingFailIn,
    TrainingProgressIn,
    TrainingProgressOut,
    TrainingResultFilesIn,
    TrainingResultIn,
    TrainingResultOut,
    TrainingResultPartsIn,
)
from app.services.dataset_uploads import PlannedFile
from app.services.training_results import Declared, Prediction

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
        actor,
        owner,
        name,
        job_id,
        data.lease,
        step=data.step,
        metrics=data.metrics,
        log=data.log,
        progress=data.progress,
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


@router.post(
    "/{owner}/{name}/jobs/{job_id}/result/files",
    status_code=status.HTTP_201_CREATED,
    summary="Announce the files of the model that was trained",
    description="They go to the model of the job as a new version, sent the way any version is: the answer says how "
    "each file is cut in parts and `parts` gives the signed addresses to send them to. The model is made here if this "
    "is the first result for its name; it is the model of the person who launched the training, who must still be "
    "able to change it. Asking again gives up the first announcement.",
)
async def result_files(
    owner: str,
    name: str,
    job_id: uuid.UUID,
    data: TrainingResultFilesIn,
    actor: ActorDep,
    service: TrainingResultServiceDep,
) -> UploadOut:
    files = [PlannedFile(path=f.path, size=f.size, content_type=f.content_type, sha256=f.sha256) for f in data.files]
    code = data.code.model_dump() if data.code else None
    view = await service.start(actor, owner, name, job_id, data.lease, files=files, message=data.message, code=code)
    return UploadOut.from_view(view)


@router.post(
    "/{owner}/{name}/jobs/{job_id}/result/parts",
    summary="Signed addresses to send parts of a file of the model to",
)
async def result_parts(
    owner: str,
    name: str,
    job_id: uuid.UUID,
    data: TrainingResultPartsIn,
    actor: ActorDep,
    service: TrainingResultServiceDep,
) -> PartsOut:
    signed = await service.part_urls(actor, owner, name, job_id, data.lease, data.file_id, data.numbers)
    return PartsOut(
        parts=[SignedPartOut(number=n, url=url) for n, url in signed], expires_in=settings.SIGNED_ADDRESS_SECONDS
    )


@router.post(
    "/{owner}/{name}/jobs/{job_id}/result",
    summary="End the job: the model is complete, here are the predictions on the held-out rows",
    description="Puts the files together into the version, with where it comes from (the job, the dataset and its "
    "version, the rows, the seed, the hyperparameters, the trainer). `predictions` has one entry for each row of the "
    "held-out file (`key`, and the label or the number): the platform compares them to the answers those rows had "
    "when the job started and computes the score itself; the trainer sends no score. `seconds`, `hardware` and "
    "`energy_kwh` are kept as declared. For a kind of task the platform does not score yet, send no predictions. "
    "Nothing is made when the predictions are wrong (422): correct and send again. Sent again after it worked, it "
    "gives the same answer.",
)
async def result(
    owner: str, name: str, job_id: uuid.UUID, data: TrainingResultIn, actor: ActorDep, service: TrainingResultServiceDep
) -> TrainingResultOut:
    if len(data.model_dump_json()) > settings.TRAINING_MAX_PREDICTIONS_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The predictions are too big")
    done = await service.complete(
        actor,
        owner,
        name,
        job_id,
        data.lease,
        predictions=[Prediction(p.key, p.prediction) for p in data.predictions],
        declared=Declared(
            data.seconds, data.hardware.model_dump(exclude_none=True) if data.hardware else None, data.energy_kwh
        ),
    )
    return TrainingResultOut(
        model=done.model, version=done.version.number, evaluation=done.evaluation.id if done.evaluation else None
    )
