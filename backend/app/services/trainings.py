"""Training jobs. A person launches a training of a model on the answers of a task and chooses the trainer; the
platform counts what there is to learn from and what is held out, and keeps the job. The trainer comes to take it (a
**claim**) under a lease that its heartbeats renew; when it stops answering, the job goes back to the queue, up to a
number of tries. It says how it goes (the **progress**) and a person can stop it. Nothing here trains a model."""

import hashlib
import random
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import settings
from app.models import Annotation, AnnotationLabel, AnnotationTask, TrainingJob
from app.models.dataset import PRIVATE
from app.models.training import DONE, FAILED, OPEN_JOB_STATUSES, QUEUED, RUNNING, STOPPED
from app.repositories.annotations import AnnotationRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.repositories.models import ModelRepository
from app.repositories.trainings import TrainingRepository
from app.services import registry, training_data
from app.services.actor import Actor
from app.services.annotations import AnnotationService
from app.services.dataset_access import EDITORS
from app.services.datasets import namespace_of
from app.services.errors import (
    InvalidTrainer,
    InvalidTraining,
    NotAllowed,
    ServiceError,
    TrainerLeft,
    TrainerOffline,
    TrainingInProgress,
    TrainingLeaseLost,
    TrainingLimitReached,
    TrainingNotAllowedForData,
    TrainingNotFound,
    TrainingTooLarge,
)
from app.services.model_access import EDITORS as MODEL_EDITORS
from app.services.model_access import ModelAccess
from app.services.trainers import TrainerService, is_online
from app.storage import ObjectStore

DEFAULT_HELD_SPLIT = "test"
DEFAULT_FRACTION = 0.2
MAX_FRACTION = 0.9
MAX_ERROR = 500
METRIC_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_./-]{0,99}$")
# What a trainer can learn the label of a row from: one label for each row.
ONE_LABEL = ("classification", "row_label")


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Outcome:
    """What a job led to, and whether its trainer is there (None for a job that is over)."""

    version: int | None = None
    evaluation: uuid.UUID | None = None
    trainer_online: bool | None = None
    # With `retrain_after`: how many rows were answered since the rows it learnt from and held out were counted.
    new_answers: int | None = None


@dataclass(frozen=True)
class Holdout:
    """Which rows are kept back to be scored: the rows answered of one split of the dataset, or a fraction of the
    answered rows drawn with a seed. Without either, the `test` split if the dataset has one, else a fifth."""

    split: str | None = None
    fraction: float | None = None
    seed: int = 0
    # The rows that an earlier training of the task held out, so that two versions are scored on the same rows.
    same_as: uuid.UUID | None = None


@dataclass(frozen=True)
class Plan:
    """What a training would learn from, counted before it starts: never the answers themselves."""

    version: int | None
    train_rows: int
    held_out_rows: int
    labels: dict[str, int] = field(default_factory=dict)
    too_few: list[str] = field(default_factory=list)
    holdout: dict[str, Any] = field(default_factory=dict)
    fingerprint: str = ""
    problems: list[str] = field(default_factory=list)
    # The rows to train on and the rows held out, and the answer counted for each row. Never shown or kept as such.
    train: list[tuple[str, int]] = field(default_factory=list)
    held: list[tuple[str, int]] = field(default_factory=list)
    chosen: dict[tuple[str, int], Annotation] = field(default_factory=dict)

    def kept(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "train_rows": self.train_rows,
            "held_out_rows": self.held_out_rows,
            "labels": self.labels,
            "too_few": self.too_few,
            "fingerprint": self.fingerprint,
            "held_rows": held_rows_of(self.held),
        }


@dataclass(frozen=True)
class SignedData:
    """A file of data as a trainer reads it: an address of the storage that stops working a little after the lease, and
    how many rows it has."""

    url: str
    rows: int
    format: str = "jsonl"


@dataclass(frozen=True)
class Claim:
    """A job for a trainer: under which lease, until when, what the task is and with which hyperparameters."""

    job: TrainingJob
    task: AnnotationTask
    labels: list[AnnotationLabel]
    lease: uuid.UUID
    expires_at: datetime
    data: dict[str, SignedData] = field(default_factory=dict)


@dataclass(frozen=True)
class Beat:
    """What a heartbeat answers: the jobs a person stopped, which the trainer has to stop cleanly."""

    stop: list[uuid.UUID]


def one_answer_per_row(answers: list[Annotation]) -> dict[tuple[str, int], Annotation]:
    """The first answer given to each row (the answers come oldest first)."""
    first: dict[tuple[str, int], Annotation] = {}
    for a in answers:
        first.setdefault((a.split, a.row_index), a)
    return first


def held_rows_of(held: list[tuple[str, int]]) -> dict[str, list[int]]:
    """The rows held out, by split: what a later training needs to hold out the same ones."""
    out: dict[str, list[int]] = {}
    for split, row in sorted(held):
        out.setdefault(split, []).append(row)
    return out


def _held_out(
    rows: list[tuple[str, int]],
    holdout: Holdout,
    splits: set[str],
    same: set[tuple[str, int]] | None = None,
) -> tuple[set[tuple[str, int]], dict]:
    if same is not None:
        return {r for r in rows if r in same}, {"same_as": str(holdout.same_as)}
    split, fraction = holdout.split, holdout.fraction
    if split is None and fraction is None:
        if DEFAULT_HELD_SPLIT in splits:
            split = DEFAULT_HELD_SPLIT
        else:
            fraction = DEFAULT_FRACTION
    if split is not None:
        if split not in splits:
            raise InvalidTraining(f"This dataset has no split {split!r}: it has {', '.join(sorted(splits))}")
        return {r for r in rows if r[0] == split}, {"split": split}
    assert fraction is not None
    if not 0 < fraction <= MAX_FRACTION:
        raise InvalidTraining(f"A fraction held out is above 0 and at most {MAX_FRACTION}")
    size = min(len(rows), max(1, round(len(rows) * fraction))) if rows else 0
    drawn = random.Random(holdout.seed).sample(sorted(rows), size)
    return set(drawn), {"fraction": fraction, "seed": holdout.seed}


def make_plan(
    task: AnnotationTask,
    labels: list[AnnotationLabel],
    answers: list[Annotation],
    splits: set[str],
    version: int | None,
    holdout: Holdout,
    max_rows: int | None = None,
    same: set[tuple[str, int]] | None = None,
) -> Plan:
    """Counts what a training would use. `problems` says why it would be refused; an empty list says it can start."""
    one = one_answer_per_row(answers)
    rows = sorted(one)
    try:
        held, described = _held_out(rows, holdout, splits, same)
    except InvalidTraining as error:
        return Plan(version, len(rows), 0, problems=[str(error)])
    train = [r for r in rows if r not in held]
    problems: list[str] = []
    names = {label.id: label.name for label in labels}
    counts: dict[str, int] = {}
    too_few: list[str] = []
    if task.type in ONE_LABEL:
        counts = dict.fromkeys(names.values(), 0)
        for r in train:
            name = names.get(one[r].label_id) if one[r].label_id else None
            if name is not None:
                counts[name] += 1
        too_few = [n for n, c in counts.items() if c < settings.TRAINING_MIN_LABEL_EXAMPLES]
    limit = min(settings.TRAINING_MAX_ROWS, max_rows or settings.TRAINING_MAX_ROWS)
    if len(rows) > limit:
        problems.append(f"A training takes at most {limit} rows, this task has {len(rows)} answered")
    if len(train) < settings.TRAINING_MIN_TRAIN_ROWS:
        problems.append(
            f"There are {len(train)} rows to train on: at least {settings.TRAINING_MIN_TRAIN_ROWS} are needed"
        )
    if len(held) < settings.TRAINING_MIN_HELD_OUT_ROWS:
        problems.append(
            f"There are {len(held)} rows held out: at least {settings.TRAINING_MIN_HELD_OUT_ROWS} are needed to score"
        )
    if too_few:
        problems.append(
            f"These labels have fewer than {settings.TRAINING_MIN_LABEL_EXAMPLES} examples to train on: "
            + ", ".join(too_few)
        )
    digest = hashlib.sha256()
    for r in rows:
        a = one[r]
        digest.update(f"{r[0]}|{r[1]}|{a.id}|{a.updated_at.isoformat()}|{r in held}\n".encode())
    return Plan(
        version,
        len(train),
        len(held),
        counts,
        too_few,
        described,
        digest.hexdigest(),
        problems,
        train,
        sorted(held),
        one,
    )


def clean_metrics(given: dict[str, Any], kept: dict[str, Any]) -> dict[str, Any]:
    """What a trainer says it measures, merged into what it said before: names and finite numbers, a few of them."""
    out = dict(kept)
    for key, value in given.items():
        if not METRIC_NAME.match(key):
            raise InvalidTraining(f"The name of a metric is letters, digits and _ . / -: {key!r}")
        if not registry.is_number(value):
            raise InvalidTraining(f"A metric is a number: {key}")
        out[key] = value
    if len(out) > settings.TRAINING_MAX_METRICS:
        raise InvalidTraining(f"A training has at most {settings.TRAINING_MAX_METRICS} metrics")
    return out


class TrainingService:
    def __init__(
        self,
        annotations: AnnotationService,
        answers: AnnotationRepository,
        trainings: TrainingRepository,
        trainers: TrainerService,
        versions: DatasetVersionRepository,
        store: ObjectStore,
        models: ModelRepository,
        access: ModelAccess,
    ) -> None:
        self._models = models
        self._access = access
        self._store = store
        self._annotations = annotations
        self._answers = answers
        self._trainings = trainings
        self._trainers = trainers
        self._versions = versions

    # ---- launching

    @staticmethod
    def _may_read(trainer: Any, dataset: Any, launcher_id: str) -> None:
        """May the rows and the answers of this dataset go to this trainer? Always to a trainer run by the owner of
        the dataset. To anybody else's only when the owner says so, with its own switch (a trainer takes the answers
        too, a preannotator does not); and a private dataset only to one that the person who launches runs: it is
        never given to a trainer that nobody who can edit the dataset uses."""
        if trainer.owner == dataset.owner.lower():
            return
        if not dataset.allow_external_trainers:
            raise TrainingNotAllowedForData(
                "The rows and the answers of this dataset do not go to a trainer run by somebody else: its owner may "
                "allow it in its settings"
            )
        if dataset.visibility == PRIVATE and trainer.owner_id != launcher_id:
            raise TrainingNotAllowedForData(
                "This dataset is private: its rows only go to a trainer that you run, or its owner runs"
            )

    async def _plan(self, task: AnnotationTask, dataset: Any, holdout: Holdout, max_rows: int | None = None) -> Plan:
        latest = await self._versions.latest(dataset.id)
        if latest is None:
            return Plan(None, 0, 0, problems=["The dataset has no rows yet"])
        counts = await self._annotations.row_counts(task, dataset)
        answers = await self._trainings.submitted_answers(task.id, latest.number)
        labels = await self._answers.labels(task.id)
        same: set[tuple[str, int]] | None = None
        if holdout.same_as is not None:
            earlier = await self._trainings.get(holdout.same_as)
            if earlier is None or earlier.task_id != task.id:
                return Plan(
                    latest.number, 0, 0, problems=["The training to hold out the same rows as is not of this task"]
                )
            if earlier.plan.get("version") != latest.number or "held_rows" not in earlier.plan:
                return Plan(
                    latest.number,
                    0,
                    0,
                    problems=["The dataset changed since that training: its rows held out are not these rows any more"],
                )
            same = {(split, row) for split, rows in earlier.plan["held_rows"].items() for row in rows}
        return make_plan(task, labels, answers, set(counts), latest.number, holdout, max_rows, same)

    async def plan(self, actor: Actor, task_id: uuid.UUID, holdout: Holdout) -> Plan:
        """What a training of this task would learn from and hold out, and why it would be refused."""
        task, dataset, role = await self._annotations.load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        return await self._plan(task, dataset, holdout)

    async def _model_for(self, actor: Actor, task: AnnotationTask, dataset: Any, name: str | None) -> str:
        """The address of the model that will hold the result. One that exists must be one the person may change and
        that does this kind of task; one that does not is made when the first result comes."""
        chosen = name or default_model_name(dataset.name, task.name)
        owner = namespace_of(actor)
        model = await self._models.get_by_name(owner, chosen)
        if model is not None:
            _, role = await self._access.get_readable_model(actor, model)
            if role not in MODEL_EDITORS:
                raise InvalidTraining(f"You cannot add a version to {owner}/{chosen}")
            if task.type not in model.tasks:
                raise InvalidTraining(f"{owner}/{chosen} does not do {task.type}: it does {', '.join(model.tasks)}")
        return f"{owner}/{chosen}"

    async def start(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        *,
        trainer: str,
        params: dict[str, Any],
        holdout: Holdout,
        model: str | None = None,
        retrain_after: int | None = None,
    ) -> TrainingJob:
        """Gives a task to a trainer. Refused when it does not train this kind of task, is not there, or is not for the
        person; when a training is already going on for the task; or when there is not enough to learn from."""
        task, dataset, role = await self._annotations.load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        owner, _, name = trainer.partition("/")
        if task.type not in training_data.SUPPORTED:
            raise InvalidTraining(f"A trainer cannot be given the answers to {task.type} yet")
        found = await self._trainers.usable(actor, owner, name)
        if task.type not in found.task_types:
            raise InvalidTraining(f"This trainer does not train {task.type}: it trains {', '.join(found.task_types)}")
        if found.modalities and dataset.modality not in found.modalities:
            raise InvalidTraining(f"This trainer does not read {dataset.modality}")
        if found.left_at is not None or not is_online(found):
            raise TrainerOffline
        self._may_read(found, dataset, actor.user_id)
        day_ago = _now() - timedelta(days=1)
        if await self._trainings.given_since(task.id, day_ago) >= settings.TRAINING_MAX_JOBS_PER_DAY:
            raise TrainingLimitReached
        if (
            await self._trainings.given_by_since(actor.user_id, day_ago)
            >= settings.TRAINING_MAX_JOBS_PER_PERSON_PER_DAY
        ):
            raise TrainingLimitReached
        if await self._trainings.busy(task.id) is not None:
            raise TrainingInProgress
        try:
            resolved = registry.resolve_params(found.params, params, InvalidTrainer, "trainer")
        except InvalidTrainer as error:
            raise InvalidTraining(str(error)) from error
        plan = await self._plan(task, dataset, holdout, found.max_rows)
        if plan.problems:
            raise InvalidTraining("; ".join(plan.problems))
        target = await self._model_for(actor, task, dataset, model)
        job = TrainingJob(
            model=target,
            task_id=task.id,
            status=QUEUED,
            trainer_id=found.id,
            trainer=f"{found.owner}/{found.name}",
            trainer_version=found.version,
            params=resolved,
            holdout=plan.holdout,
            retrain_after=retrain_after,
            plan=plan.kept(),
            started_by=actor.user_id,
            started_by_username=actor.username,
        )
        self._trainings.add(job)
        await self._trainings.flush()
        try:
            await self._write_data(actor, job, task, dataset, plan)
        except BaseException:
            await self._trainings.rollback()
            await self._store.delete_many(training_data_keys(job.id))
            raise
        await self._trainings.commit()
        await self._trainings.refresh(job)
        return job

    async def _write_data(self, actor: Actor, job: TrainingJob, task: AnnotationTask, dataset: Any, plan: Plan) -> None:
        """Makes the two files of the job: the rows to train on with their answer, and the rows held out without."""
        labels = await self._answers.labels(task.id)
        inputs = await training_data.read_inputs(
            self._annotations, actor, task, dataset, set(plan.train) | set(plan.held)
        )
        answers = await training_data.answers_of(self._answers, task, labels, [plan.chosen[row] for row in plan.train])
        train = [
            {"split": s, "row_index": i, **inputs[(s, i)], "answer": answers[plan.chosen[(s, i)].id]}
            for s, i in plan.train
            if (s, i) in inputs
        ]
        held = [
            {"key": training_data.row_key(s, i), "split": s, "row_index": i, **inputs[(s, i)]}
            for s, i in plan.held
            if (s, i) in inputs
        ]
        if task.type in training_data.SCORED:
            # The answers of the rows held out, as they are now: what the predictions will be compared to, so that a
            # later correction does not change an old score. It is never given to anybody.
            truth_of = await training_data.answers_of(
                self._answers, task, labels, [plan.chosen[row] for row in plan.held]
            )
            truth = [
                {
                    "key": training_data.row_key(s, i),
                    "answer": training_data.truth_of(task.type, truth_of[plan.chosen[(s, i)].id]),
                }
                for s, i in plan.held
                if (s, i) in inputs
            ]
            truth_key = training_data.key_of(job.id, training_data.TRUTH)
            await self._store.put(truth_key, training_data.lines(truth), training_data.CONTENT_TYPE)
            job.truth_key = truth_key
        keys: list[str] = []
        files = [
            (part, training_data.lines(records))
            for part, records in ((training_data.TRAIN, train), (training_data.HELD_OUT, held))
        ]
        if sum(len(body) for _, body in files) > settings.TRAINING_MAX_BYTES:
            raise TrainingTooLarge(
                f"The rows of this training are larger than {settings.TRAINING_MAX_BYTES // 1024**2} MB: "
                "train on fewer rows"
            )
        for part, body in files:
            key = training_data.key_of(job.id, part)
            await self._store.put(key, body, training_data.CONTENT_TYPE)
            keys.append(key)
        job.data_keys = keys
        job.plan = {**job.plan, "train_rows": len(train), "held_out_rows": len(held)}
        if len(train) < settings.TRAINING_MIN_TRAIN_ROWS or len(held) < settings.TRAINING_MIN_HELD_OUT_ROWS:
            raise InvalidTraining("Too many rows of the dataset could not be read: try again")

    async def release(self, job: TrainingJob) -> None:
        """Lets go of the files made for a job that is over. The truth of a job that is done stays until its score is
        computed (the sweep lets it go then)."""
        if job.data_keys:
            await self._store.delete_many(list(job.data_keys))
            job.data_keys = []
        if job.truth_key and job.status != DONE:
            await self._store.delete(job.truth_key)
            job.truth_key = None

    # ---- what a person sees and does

    async def _job(self, actor: Actor, job_id: uuid.UUID) -> TrainingJob:
        job = await self._trainings.get(job_id)
        if job is None:
            raise TrainingNotFound
        try:
            _, _, role = await self._annotations.load(actor, job.task_id)
        except ServiceError as error:
            raise TrainingNotFound from error
        if role not in EDITORS:
            raise TrainingNotFound
        return job

    async def get(self, actor: Actor, job_id: uuid.UUID) -> TrainingJob:
        return await self._job(actor, job_id)

    async def outcomes(self, jobs: list[TrainingJob]) -> dict[uuid.UUID, Outcome]:
        """What each job made (the version, the evaluation that scores it) and, for a job that waits or goes on, whether
        its trainer is still there: a trainer that is gone is told on the job, not left unsaid."""
        made = await self._trainings.outcomes(jobs)
        trainers = await self._trainings.trainers_of(jobs)
        out: dict[uuid.UUID, Outcome] = {}
        for job in jobs:
            version, evaluation = made[job.id]
            online = None
            if job.status in OPEN_JOB_STATUSES:
                trainer = trainers.get(job.trainer_id) if job.trainer_id else None
                online = trainer is not None and trainer.left_at is None and is_online(trainer)
            new = None
            if job.status == DONE and job.retrain_after is not None and job.plan.get("version") is not None:
                answered = one_answer_per_row(await self._trainings.submitted_answers(job.task_id, job.plan["version"]))
                new = max(0, len(answered) - job.plan.get("train_rows", 0) - job.plan.get("held_out_rows", 0))
            out[job.id] = Outcome(version, evaluation, online, new)
        return out

    async def of_task(self, actor: Actor, task_id: uuid.UUID) -> list[TrainingJob]:
        _, _, role = await self._annotations.load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        return await self._trainings.of_task(task_id)

    async def stop(self, actor: Actor, job_id: uuid.UUID) -> TrainingJob:
        """Stops a job that waits or goes on. The trainer is told at its next heartbeat. Doing it again changes
        nothing."""
        job = await self._job(actor, job_id)
        if job.status in OPEN_JOB_STATUSES:
            if job.status == QUEUED:
                job.lease_token = job.lease_until = None
            job.status = STOPPED
            await self.release(job)
            await self._trainings.commit()
            await self._trainings.refresh(job)
        return job

    # ---- the trainer

    async def heartbeat(self, actor: Actor, owner: str, name: str) -> tuple[Any, Beat]:
        """A sign of life of the trainer: it also keeps its running jobs under its lease, and says which ones a
        person stopped."""
        view = await self._trainers.heartbeat(actor, owner, name)
        now = _now()
        until = now + timedelta(seconds=settings.TRAINING_LEASE_SECONDS)
        for job in await self._trainings.running_of(view.trainer.id):
            job.lease_until = until
        stop = await self._trainings.told_to_stop(view.trainer.id)
        await self._trainings.commit()
        return view, Beat([j.id for j in stop])

    async def claim(self, actor: Actor, owner: str, name: str) -> Claim | None:
        """The next job for a trainer, or None when there is nothing to do (or it is full). Asking is a sign of
        life."""
        found = await self._trainers.own(actor, owner, name)
        if found.left_at is not None:
            raise TrainerLeft
        await self._trainers.touch(found)
        now = _now()
        running = await self._trainings.running_of(found.id)
        for job in running:
            if job.lease_until is not None and job.lease_until < now:
                self._requeue(job)
        running = [j for j in running if j.status == RUNNING]
        if len(running) >= found.max_jobs:
            await self._trainings.commit()
            return None
        job = await self._trainings.next_queued(found.id)
        if job is None:
            await self._trainings.commit()
            return None
        launcher = Actor(user_id=job.started_by, username=job.started_by_username)
        try:
            task, dataset, role = await self._annotations.load(launcher, job.task_id)
            if role not in EDITORS:
                raise NotAllowed
        except ServiceError:
            job.status, job.error = FAILED, "The person who launched this training can no longer read the dataset"
            await self.release(job)
            await self._trainings.commit()
            return None
        try:
            self._may_read(found, dataset, job.started_by)
        except TrainingNotAllowedForData as error:
            job.status, job.error = FAILED, str(error)
            await self.release(job)
            await self._trainings.commit()
            return None
        lease, until = uuid.uuid4(), now + timedelta(seconds=settings.TRAINING_LEASE_SECONDS)
        job.status, job.lease_token, job.lease_until, job.tries = RUNNING, lease, until, job.tries + 1
        job.started_at = job.started_at or now
        labels = await self._answers.labels(task.id)
        expires_in = settings.TRAINING_LEASE_SECONDS + settings.TRAINING_DATA_URL_GRACE_SECONDS
        data = {
            part: SignedData(await self._store.presign_get(key, expires_in), job.plan.get(f"{part}_rows", 0))
            for part, key in zip(("train", "held_out"), job.data_keys, strict=False)
        }
        await self._trainings.commit()
        return Claim(job, task, labels, lease, until, data)

    async def held(self, actor: Actor, owner: str, name: str, job_id: uuid.UUID, lease: uuid.UUID) -> TrainingJob:
        """The job of this trainer under this lease. Raises TrainingNotFound, TrainingLeaseLost."""
        found = await self._trainers.own(actor, owner, name)
        job = await self._trainings.get(job_id)
        if job is None or job.trainer_id != found.id:
            raise TrainingNotFound
        if job.lease_token != lease:
            raise TrainingLeaseLost
        return job

    async def progress(
        self,
        actor: Actor,
        owner: str,
        name: str,
        job_id: uuid.UUID,
        lease: uuid.UUID,
        *,
        step: str | None,
        metrics: dict[str, Any],
        log: list[str],
        progress: float | None = None,
    ) -> bool:
        """How it goes, as the trainer says it: a step, its own metrics, a few lines of log. It keeps the lease. Returns
        True when a person stopped the job: the trainer stops cleanly (it holds no lease after that)."""
        job = await self.held(actor, owner, name, job_id, lease)
        if job.status == STOPPED:
            job.lease_token = job.lease_until = None
            await self._trainings.commit()
            return True
        if job.status != RUNNING:
            raise TrainingLeaseLost
        if step is not None:
            job.step = step[:200]
        job.metrics = clean_metrics(metrics, job.metrics)
        if progress is not None:
            job.progress = progress
        if metrics:
            point = {"at": _now().isoformat(), "step": job.step, "metrics": metrics}
            job.history = [*job.history, point][-settings.TRAINING_MAX_HISTORY :]
        lines = [line[: settings.TRAINING_MAX_LOG_LINE] for line in log]
        job.logs = [*job.logs, *lines][-settings.TRAINING_MAX_LOG_LINES :]
        job.lease_until = _now() + timedelta(seconds=settings.TRAINING_LEASE_SECONDS)
        await self._trainings.commit()
        return False

    async def fail(self, actor: Actor, owner: str, name: str, job_id: uuid.UUID, lease: uuid.UUID, reason: str) -> None:
        """The trainer says it could not do the job."""
        job = await self.held(actor, owner, name, job_id, lease)
        if job.status == RUNNING:
            job.status, job.error = FAILED, reason[:MAX_ERROR]
            await self.release(job)
        job.lease_token = job.lease_until = None
        await self._trainings.commit()

    # ---- the sweep

    @staticmethod
    def _requeue(job: TrainingJob) -> None:
        """A job whose trainer stopped answering goes back to the queue, or fails when it had its tries."""
        job.lease_token = job.lease_until = None
        if job.tries >= settings.TRAINING_MAX_TRIES:
            job.status, job.error = FAILED, "The trainer stopped answering"
        else:
            job.status = QUEUED

    async def sweep(self) -> int:
        """Gives back the jobs whose lease ended, fails the ones that ran too long or wait for a trainer that is gone,
        and lets go of the leases of the jobs a person stopped. Returns how many jobs changed."""
        now = _now()
        gone_before = now - timedelta(seconds=settings.TRAINING_ABANDON_AFTER_SECONDS)
        changed = 0
        for job in await self._trainings.open_jobs():
            before = job.status
            if job.status == RUNNING:
                if job.started_at and now - job.started_at > timedelta(seconds=settings.TRAINING_MAX_RUNNING_SECONDS):
                    job.status, job.error = FAILED, "The training ran for too long"
                    job.lease_token = job.lease_until = None
                elif job.lease_until is not None and job.lease_until < now:
                    self._requeue(job)
            if job.status == QUEUED:
                trainer = await self._trainings.trainer_of(job)
                if trainer is None or (trainer.left_at or trainer.last_seen_at) < gone_before:
                    job.status, job.error = FAILED, "The trainer is gone"
            if job.status not in OPEN_JOB_STATUSES:
                await self.release(job)
            changed += job.status != before
        for job in await self._trainings.ended_with_data():
            await self.release(job)
        for job in await self._trainings.scored_with_truth():
            if job.truth_key:
                await self._store.delete(job.truth_key)
            job.truth_key = None
        for job in await self._trainings.stopped_with_lease():
            if job.lease_until is None or job.lease_until < now:
                job.lease_token = job.lease_until = None
        await self._trainings.commit()
        return changed


def training_data_keys(job_id: uuid.UUID) -> list[str]:
    return [
        training_data.key_of(job_id, part)
        for part in (training_data.TRAIN, training_data.HELD_OUT, training_data.TRUTH)
    ]


def default_model_name(dataset: str, task: str) -> str:
    """The name of the model when the person gives none: the dataset and the task, as an address allows."""
    slug = re.sub(r"[^a-z0-9._-]+", "-", f"{dataset}-{task}".lower()).strip("-._")
    return slug[:100] or "model"


__all__ = ["Beat", "Claim", "Holdout", "Plan", "SignedData", "TrainingService", "make_plan"]
