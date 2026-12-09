import uuid
from datetime import datetime

from sqlalchemy import and_, exists, func, or_, select

from app.models import Annotation, ModelEvaluation, ModelVersion, Trainer, TrainingJob
from app.models.model_evaluation import PENDING, UPLOADING
from app.models.model_evaluation import RUNNING as EVALUATING
from app.models.training import DONE, OPEN_JOB_STATUSES, QUEUED, RUNNING, STOPPED
from app.repositories.base import Repository


class TrainingRepository(Repository):
    def add(self, job: TrainingJob) -> None:
        self._db.add(job)

    async def refresh(self, job: TrainingJob) -> None:
        """Reads the job again: the database sets `updated_at` when it changes."""
        await self._db.refresh(job)

    async def get(self, job_id: uuid.UUID) -> TrainingJob | None:
        return await self._db.get(TrainingJob, job_id)

    async def of_task(self, task_id: uuid.UUID) -> list[TrainingJob]:
        result = await self._db.execute(
            select(TrainingJob).where(TrainingJob.task_id == task_id).order_by(TrainingJob.created_at.desc())
        )
        return list(result.scalars())

    async def busy(self, task_id: uuid.UUID) -> TrainingJob | None:
        """A job that waits or goes on for this task (only one at a time)."""
        result = await self._db.execute(
            select(TrainingJob)
            .where(TrainingJob.task_id == task_id, TrainingJob.status.in_(OPEN_JOB_STATUSES))
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def given_since(self, task_id: uuid.UUID, since: datetime) -> int:
        """How many jobs this task had since then, whatever became of them."""
        return (
            await self._db.scalar(
                select(func.count())
                .select_from(TrainingJob)
                .where(TrainingJob.task_id == task_id, TrainingJob.created_at >= since)
            )
            or 0
        )

    async def given_by_since(self, user_id: str, since: datetime) -> int:
        """How many jobs this person launched since then, on any task."""
        return (
            await self._db.scalar(
                select(func.count())
                .select_from(TrainingJob)
                .where(TrainingJob.started_by == user_id, TrainingJob.created_at >= since)
            )
            or 0
        )

    async def running_of(self, trainer_id: uuid.UUID) -> list[TrainingJob]:
        result = await self._db.execute(
            select(TrainingJob).where(TrainingJob.trainer_id == trainer_id, TrainingJob.status == RUNNING)
        )
        return list(result.scalars())

    async def next_queued(self, trainer_id: uuid.UUID) -> TrainingJob | None:
        """The oldest job waiting for this trainer. Locked, so that two calls of the same trainer do not take it."""
        result = await self._db.execute(
            select(TrainingJob)
            .where(TrainingJob.trainer_id == trainer_id, TrainingJob.status == QUEUED)
            .order_by(TrainingJob.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        return result.scalar_one_or_none()

    async def told_to_stop(self, trainer_id: uuid.UUID) -> list[TrainingJob]:
        """Stopped by a person while the trainer still holds the lease: it has to be told."""
        result = await self._db.execute(
            select(TrainingJob).where(
                TrainingJob.trainer_id == trainer_id,
                TrainingJob.status == STOPPED,
                TrainingJob.lease_token.is_not(None),
            )
        )
        return list(result.scalars())

    async def open_jobs(self) -> list[TrainingJob]:
        result = await self._db.execute(select(TrainingJob).where(TrainingJob.status.in_(OPEN_JOB_STATUSES)))
        return list(result.scalars())

    async def ended_with_data(self) -> list[TrainingJob]:
        """The jobs that are over and still hold files in the storage. A job that is done keeps its truth, for the
        score, until `scored_with_truth` finds it."""
        result = await self._db.execute(
            select(TrainingJob).where(
                TrainingJob.status.notin_(OPEN_JOB_STATUSES),
                or_(
                    func.jsonb_array_length(TrainingJob.data_keys) > 0,
                    and_(TrainingJob.truth_key.is_not(None), TrainingJob.status != DONE),
                ),
            )
        )
        return list(result.scalars())

    async def scored_with_truth(self) -> list[TrainingJob]:
        """The jobs that are done, whose score is not being computed any more, and that still hold their truth."""
        waiting = exists().where(
            ModelEvaluation.training_job_id == TrainingJob.id,
            ModelEvaluation.status.in_((UPLOADING, PENDING, EVALUATING)),
        )
        result = await self._db.execute(
            select(TrainingJob).where(TrainingJob.status == DONE, TrainingJob.truth_key.is_not(None), ~waiting)
        )
        return list(result.scalars())

    async def stopped_with_lease(self) -> list[TrainingJob]:
        result = await self._db.execute(
            select(TrainingJob).where(TrainingJob.status == STOPPED, TrainingJob.lease_token.is_not(None))
        )
        return list(result.scalars())

    async def submitted_answers(self, task_id: uuid.UUID, version_number: int) -> list[Annotation]:
        """The answers given for good to the rows as they are in this version, the oldest first."""
        result = await self._db.execute(
            select(Annotation)
            .where(
                Annotation.task_id == task_id,
                Annotation.status == "submitted",
                Annotation.version_number == version_number,
            )
            .order_by(Annotation.created_at, Annotation.id)
        )
        return list(result.scalars())

    async def outcomes(self, jobs: list[TrainingJob]) -> dict[uuid.UUID, tuple[int | None, uuid.UUID | None]]:
        """For each job, the number of the version it made and the id of the evaluation that scores it."""
        ids = [j.id for j in jobs]
        if not ids:
            return {}
        versions = {
            row.id: row.number
            for row in await self._db.execute(
                select(ModelVersion.id, ModelVersion.number).where(
                    ModelVersion.id.in_([j.version_id for j in jobs if j.version_id])
                )
            )
        }
        found = await self._db.execute(
            select(ModelEvaluation.training_job_id, ModelEvaluation.id).where(ModelEvaluation.training_job_id.in_(ids))
        )
        scores = {job_id: evaluation_id for job_id, evaluation_id in found}
        return {j.id: (versions.get(j.version_id) if j.version_id else None, scores.get(j.id)) for j in jobs}

    async def trainers_of(self, jobs: list[TrainingJob]) -> dict[uuid.UUID, Trainer]:
        ids = {j.trainer_id for j in jobs if j.trainer_id}
        if not ids:
            return {}
        result = await self._db.execute(select(Trainer).where(Trainer.id.in_(ids)))
        return {t.id: t for t in result.scalars()}

    async def trainer_of(self, job: TrainingJob) -> Trainer | None:
        return await self._db.get(Trainer, job.trainer_id) if job.trainer_id else None
