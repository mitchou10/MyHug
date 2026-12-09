import uuid
from datetime import datetime

from sqlalchemy import func, select

from app.models import Annotation, Trainer, TrainingJob
from app.models.training import OPEN_JOB_STATUSES, QUEUED, RUNNING, STOPPED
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
        """The jobs that are over and still hold files in the storage."""
        result = await self._db.execute(
            select(TrainingJob).where(
                TrainingJob.status.notin_(OPEN_JOB_STATUSES), func.jsonb_array_length(TrainingJob.data_keys) > 0
            )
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

    async def trainer_of(self, job: TrainingJob) -> Trainer | None:
        return await self._db.get(Trainer, job.trainer_id) if job.trainer_id else None
