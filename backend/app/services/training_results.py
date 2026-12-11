"""What comes out of a training: a new version of a model, where it comes from, and a score the platform computes.

The trainer sends its files through the same upload as anybody who adds a version to a model (the signed addresses, the
parts, the checks), **for the person who launched the training**, who must still be able to change the model. It then
sends its predictions on the rows that were held out; the platform compares them to the answers those rows had when
the job started and makes an evaluation of the version, as for any predictions somebody sends. The trainer never sends
a score. What it says of its run (the time, the hardware, the energy) is kept as **declared**."""

import json
import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.jobs import Jobs
from app.models import ModelEvaluation, ModelVersion, TrainingJob
from app.models.model_evaluation import PENDING, PREDICTIONS
from app.models.training import DONE, RUNNING
from app.repositories.annotations import AnnotationRepository
from app.repositories.model_evaluations import ModelEvaluationRepository
from app.repositories.model_uploads import ModelUploadRepository
from app.repositories.model_versions import ModelVersionRepository
from app.repositories.models import ModelRepository
from app.services import training_data
from app.services.actor import Actor
from app.services.annotations import TABULAR, AnnotationService
from app.services.dataset_uploads import PlannedFile
from app.services.errors import (
    InvalidTrainingResult,
    ModelNameTaken,
    ServiceError,
    TrainingLeaseLost,
    UploadClosed,
    UploadNotFound,
)
from app.services.model_access import ModelAccess
from app.services.model_evaluations import CONTENT_TYPES, predictions_key
from app.services.model_uploads import ModelUploadService, ModelUploadView
from app.services.models import ModelService
from app.services.trainings import TrainingService
from app.storage import ObjectStore


@dataclass(frozen=True)
class Result:
    """What a finished job made: the model and its version, and the evaluation that scores it (none for a kind of
    task the platform cannot score yet)."""

    job: TrainingJob
    model: str
    version: ModelVersion
    evaluation: ModelEvaluation | None


@dataclass(frozen=True)
class Prediction:
    key: str
    prediction: Any


@dataclass(frozen=True)
class Declared:
    """What the trainer says of its run. The platform cannot see any of it."""

    seconds: float | None = None
    hardware: dict[str, Any] | None = None
    energy_kwh: float | None = None


def _launcher(job: TrainingJob) -> Actor:
    return Actor(user_id=job.started_by, username=job.started_by_username)


class TrainingResultService:
    def __init__(
        self,
        trainings: TrainingService,
        annotations: AnnotationService,
        answers: AnnotationRepository,
        models: ModelRepository,
        versions: ModelVersionRepository,
        model_service: ModelService,
        access: ModelAccess,
        uploads: ModelUploadService,
        upload_rows: ModelUploadRepository,
        evaluations: ModelEvaluationRepository,
        store: ObjectStore,
        jobs: Jobs,
    ) -> None:
        self._trainings = trainings
        self._annotations = annotations
        self._answers = answers
        self._models = models
        self._versions = versions
        self._model_service = model_service
        self._access = access
        self._uploads = uploads
        self._upload_rows = upload_rows
        self._evaluations = evaluations
        self._store = store
        self._jobs = jobs

    # ---- the files of the model

    async def _running(
        self, actor: Actor, owner: str, name: str, job_id: uuid.UUID, lease: uuid.UUID
    ) -> tuple[TrainingJob, Actor]:
        job = await self._trainings.held(actor, owner, name, job_id, lease)
        if job.status != RUNNING:
            raise TrainingLeaseLost
        return job, _launcher(job)

    async def start(
        self,
        actor: Actor,
        owner: str,
        name: str,
        job_id: uuid.UUID,
        lease: uuid.UUID,
        *,
        files: list[PlannedFile],
        message: str,
        code: dict | None = None,
    ) -> ModelUploadView:
        """Announces the files of the model. The model is made now if this is the first result for its name. A
        second call gives up the first upload (a trainer that starts again after an interruption)."""
        job, launcher = await self._running(actor, owner, name, job_id, lease)
        task, dataset, _ = await self._annotations.load(launcher, job.task_id)
        model_owner, _, model_name = job.model.partition("/")
        model = await self._models.get_by_name(model_owner, model_name)
        if model is None:
            try:
                await self._model_service.create(
                    launcher,
                    name=model_name,
                    description=f"Trained on {dataset.owner}/{dataset.name} by {job.trainer}.",
                    tasks=[task.type],
                    inputs=[dataset.modality],
                    visibility=dataset.visibility,
                )
            except ModelNameTaken:  # somebody made it a moment ago: it is checked below
                pass
        try:
            model = await self._access.get_editable(launcher, model_owner, model_name)
        except ServiceError as error:
            raise InvalidTrainingResult(f"{job.model} can no longer be changed by who launched the training") from error
        if task.type not in model.tasks:
            raise InvalidTrainingResult(f"{job.model} does not do {task.type}")
        if job.upload_id is not None:
            try:
                await self._uploads.abort(launcher, job.upload_id)
            except (UploadClosed, UploadNotFound):
                pass
        view = await self._uploads.start(
            launcher, model_owner, model_name, files=files, remove=[], message=message, code=code
        )
        job.upload_id = view.upload.id
        await self._upload_rows.commit()
        return view

    async def part_urls(
        self,
        actor: Actor,
        owner: str,
        name: str,
        job_id: uuid.UUID,
        lease: uuid.UUID,
        file_id: uuid.UUID,
        numbers: list[int],
    ) -> list[tuple[int, str]]:
        job, launcher = await self._running(actor, owner, name, job_id, lease)
        if job.upload_id is None:
            raise InvalidTrainingResult("Announce the files of the model first")
        return await self._uploads.part_urls(launcher, job.upload_id, file_id, numbers)

    # ---- the predictions

    async def _truth(self, job: TrainingJob) -> dict[str, Any]:
        stored = await self._store.get(job.truth_key) if job.truth_key else None
        if stored is None:
            raise InvalidTrainingResult("The answers this training is scored against are no longer there")
        return {row["key"]: row["answer"] for row in map(json.loads, stored.data.decode().splitlines())}

    async def _checked(
        self, job: TrainingJob, task_type: str, labels: set[str], predictions: list[Prediction]
    ) -> list[Prediction]:
        """The predictions, if there is exactly one for each row held out and each is an answer the task can have."""
        truth = await self._truth(job)
        seen: set[str] = set()
        for p in predictions:
            if p.key not in truth:
                raise InvalidTrainingResult(f"{p.key} is not one of the rows held out")
            if p.key in seen:
                raise InvalidTrainingResult(f"{p.key} has two predictions")
            seen.add(p.key)
            if task_type == "regression":
                ok = isinstance(p.prediction, int | float) and not isinstance(p.prediction, bool)
                if not ok or not math.isfinite(p.prediction):
                    raise InvalidTrainingResult(f"The prediction for {p.key} is not a finite number")
            elif not isinstance(p.prediction, str) or p.prediction not in labels:
                raise InvalidTrainingResult(f"The prediction for {p.key} is not one of the labels of the task")
        if missing := sorted(set(truth) - seen):
            raise InvalidTrainingResult(
                f"{len(missing)} of the {len(truth)} rows held out have no prediction, the first is {missing[0]}"
            )
        return predictions

    # ---- finishing

    async def complete(
        self,
        actor: Actor,
        owner: str,
        name: str,
        job_id: uuid.UUID,
        lease: uuid.UUID,
        *,
        predictions: list[Prediction],
        declared: Declared,
    ) -> Result:
        """Puts the files together into the version, makes the evaluation of the predictions, and ends the job. Said
        again after it worked it gives the same result. Nothing is made when the predictions are not what they must
        be: the trainer corrects them and sends again."""
        found = await self._trainings.held(actor, owner, name, job_id, lease)
        launcher = _launcher(found)
        if found.status == DONE:
            return await self._result_of(found)
        job, _ = await self._running(actor, owner, name, job_id, lease)
        task, dataset, _ = await self._annotations.load(launcher, job.task_id)
        if job.upload_id is None:
            raise InvalidTrainingResult("Send the files of the model first")
        scored = bool(job.truth_key)
        if scored:
            labels = {label.name for label in await self._answers.labels(task.id)}
            predictions = await self._checked(job, task.type, labels, predictions)
        elif predictions:
            raise InvalidTrainingResult(f"The platform does not score {task.type} yet: send no predictions")

        address = f"{dataset.owner}/{dataset.name}"
        upload = await self._upload_rows.get(job.upload_id)
        if upload is None:
            raise InvalidTrainingResult("The upload of the model is gone: send the files again")
        upload.provenance = self._provenance(job, task.type, address, declared)
        names = [label.name for label in await self._answers.labels(task.id)]
        upload.contract = _contract(task.type, names)
        upload.hyperparameters = job.params or None  # what it was made with: the values the person gave
        upload.trained_on = [  # the dataset and the version it learnt from, as the platform counted them
            {
                "dataset_id": str(dataset.id),
                "address": address.lower(),
                "dataset_version": job.plan.get("version"),
                "task": task.type,
                "annotation_id": str(task.id),
                "annotation": task.name,
                "rows": job.plan.get("train_rows"),
                "role": "train",
                "private": dataset.visibility == "private",
            }
        ]
        version = await self._uploads.complete(launcher, job.upload_id)

        evaluation: ModelEvaluation | None = None
        if scored:
            evaluation = await self._evaluate(job, task.type, dataset, address, version, predictions, declared)
        job.status, job.version_id = DONE, version.id
        job.result = {k: v for k, v in _declared(declared).items() if v is not None}
        job.lease_until = None  # the token stays, so that a trainer that did not hear the answer can ask again
        await self._trainings.release(job)
        await self._upload_rows.commit()
        if evaluation is not None:
            await self._jobs.evaluate(evaluation.id)
        return Result(job, job.model, version, evaluation)

    async def _evaluate(
        self,
        job: TrainingJob,
        task_type: str,
        dataset: Any,
        address: str,
        version: ModelVersion,
        predictions: list[Prediction],
        declared: Declared,
    ) -> ModelEvaluation:
        evaluation_id = uuid.uuid4()
        key = predictions_key(evaluation_id, "jsonl")
        body = training_data.lines([{"key": p.key, "prediction": p.prediction} for p in predictions])
        await self._store.put(key, body, CONTENT_TYPES["jsonl"])
        inference = {k: v for k, v in {"seconds": declared.seconds, "hardware": declared.hardware}.items() if v}
        evaluation = ModelEvaluation(
            id=evaluation_id,
            model_id=version.model_id,
            version_id=version.id,
            version_number=version.number,
            task=task_type,
            dataset_id=dataset.id,
            dataset_address=address,
            dataset_version=job.plan.get("version"),
            split="held out",
            target_column="answer",
            key_column="key",
            prediction_column="prediction",
            source=PREDICTIONS,
            status=PENDING,
            predictions_key=key,
            predictions_format="jsonl",
            predictions_size=len(body),
            truth_key=job.truth_key,
            training_job_id=job.id,
            inference=inference or None,
            note=f"Scored by the platform on the rows held out of the training {job.id}",
            created_by=job.started_by,
            created_by_username=job.started_by_username,
        )
        self._evaluations.add(evaluation)
        return evaluation

    @staticmethod
    def _provenance(job: TrainingJob, task_type: str, address: str, declared: Declared) -> dict[str, Any]:
        """Where a version comes from. What the platform counted and what the trainer said are kept apart."""
        return {
            "training_job": str(job.id),
            "dataset": address,
            "dataset_version": job.plan.get("version"),
            "task": task_type,
            "train_rows": job.plan.get("train_rows"),
            "held_out_rows": job.plan.get("held_out_rows"),
            "holdout": job.holdout,
            "seed": job.holdout.get("seed"),
            "params": job.params,
            "trainer": job.trainer,
            "trainer_version": job.trainer_version,
            "declared": {
                **{k: v for k, v in _declared(declared).items() if v is not None},
                "metrics": job.metrics,
            },
            "trained_at": datetime.now(UTC).isoformat(),
        }

    async def _result_of(self, job: TrainingJob) -> Result:
        version = await self._versions.get_by_id(job.version_id) if job.version_id else None
        if version is None:
            raise InvalidTrainingResult("The version this training made was deleted")
        evaluation = await self._evaluations.of_job(job.id)
        return Result(job, job.model, version, evaluation)


def _contract(task_type: str, labels: list[str]) -> dict[str, Any]:
    """What a version trained here takes and gives, from the task it learnt: the platform knows it, the trainer is not
    asked. A table task takes a row, the others a text; a regression gives a number, the others one of the labels."""
    table = task_type in TABULAR
    given: dict[str, Any] = {"task": task_type}
    if task_type == "regression":
        given["value"] = {"name": "value", "kind": "number"}
    elif labels:
        given["labels"] = labels
    return {
        "input": [{"name": "row" if table else "text", "kind": "table" if table else "text"}],
        "output": given,
        "params": [],
    }


def _declared(declared: Declared) -> dict[str, Any]:
    return {"seconds": declared.seconds, "hardware": declared.hardware, "energy_kwh": declared.energy_kwh}


__all__ = ["Declared", "Prediction", "Result", "TrainingResultService"]
