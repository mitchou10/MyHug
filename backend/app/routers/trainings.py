import uuid

from fastapi import APIRouter, status

from app.routers.deps import ActorDep, TrainingServiceDep
from app.schemas.training import HoldoutIn, PlanOut, TrainingIn, TrainingOut

router = APIRouter(tags=["training"])


@router.post(
    "/api/tasks/{task_id}/trainings/plan",
    summary="What a training would learn from and hold out",
    description="Counts, before anything starts: the rows to train on, the rows held out, the examples of each label, "
    "and `problems` (why it would be refused). The answers of the held-out rows are never given to a trainer. For the "
    "people who can edit the dataset.",
)
async def plan(
    task_id: uuid.UUID, actor: ActorDep, service: TrainingServiceDep, data: HoldoutIn | None = None
) -> PlanOut:
    return PlanOut.of(await service.plan(actor, task_id, (data or HoldoutIn()).to_holdout()))


@router.post(
    "/api/tasks/{task_id}/trainings",
    status_code=status.HTTP_201_CREATED,
    summary="Launch a training: give a task to a trainer",
    description="For the people who can edit the dataset. The trainer (`owner/name`) must train this kind of task and "
    "be there; its hyperparameters are checked against its schema. Trains on the answers given for good to the "
    "dataset as it is now (one for each row: the first); the held-out rows are scored by the platform. Refused (409) "
    "while another training of the task is waiting or going on, (422) when there is not enough to learn from, (429) "
    "after too many in a day.",
)
async def start(task_id: uuid.UUID, data: TrainingIn, actor: ActorDep, service: TrainingServiceDep) -> TrainingOut:
    job = await service.start(
        actor,
        task_id,
        trainer=data.trainer,
        params=data.params,
        holdout=data.holdout.to_holdout(),
        model=data.model,
        retrain_after=data.retrain_after,
    )
    return TrainingOut.of(job)


@router.get("/api/tasks/{task_id}/trainings", summary="The trainings of a task, the latest first")
async def list_trainings(task_id: uuid.UUID, actor: ActorDep, service: TrainingServiceDep) -> list[TrainingOut]:
    jobs = await service.of_task(actor, task_id)
    outcomes = await service.outcomes(jobs)
    return [TrainingOut.of(job, outcomes[job.id]) for job in jobs]


@router.get("/api/trainings/{training_id}", summary="One training, with how it goes")
async def get_training(training_id: uuid.UUID, actor: ActorDep, service: TrainingServiceDep) -> TrainingOut:
    job = await service.get(actor, training_id)
    return TrainingOut.of(job, (await service.outcomes([job]))[job.id])


@router.post(
    "/api/trainings/{training_id}/stop",
    summary="Stop a training",
    description="A job that waits stops at once; one that goes on is told at the next heartbeat of its trainer. Doing "
    "it again changes nothing.",
)
async def stop(training_id: uuid.UUID, actor: ActorDep, service: TrainingServiceDep) -> TrainingOut:
    job = await service.stop(actor, training_id)
    return TrainingOut.of(job, (await service.outcomes([job]))[job.id])
