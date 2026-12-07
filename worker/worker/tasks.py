import logging
import uuid

from worker.backend import Backend
from worker.celery_app import celery_app
from worker.code import CodeLookup, Pinned, RateLimited
from worker.config import settings
from worker.copier import make_copy, make_media_copy
from worker.errors import CodeProblem, EvaluationProblem, FileProblem
from worker.evaluator import compute
from worker.reader import fingerprint, read

logger = logging.getLogger(__name__)


def _backend() -> Backend:
    return Backend()


def _lookup() -> CodeLookup:
    return CodeLookup()


@celery_app.task(
    name="datasets.process_version",  # the name the API queues it by
    autoretry_for=(Exception,),  # what is not the file's fault: the API or the storage was down
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=3,
)
def process_version(version_id: str) -> str | None:
    """Reads the files of a version and tells the API what they hold. Returns where the version ended, or None when
    there was nothing to do (read already, or taken by another worker)."""
    api, version = _backend(), uuid.UUID(version_id)
    files = api.claim(version)
    if files is None:
        return None
    try:
        found = [read(api, file) for file in files]
    except FileProblem as error:
        logger.warning("Version %s cannot be read: %s", version, error)
        return api.failure(version, str(error))
    except Exception:
        api.release(version)  # not the file's fault: it is taken again by the retry
        raise
    return api.result(version, found)


@celery_app.task(
    name="models.process_version",  # the name the API queues it by
    autoretry_for=(Exception,),  # what is not the file's fault: the API or the storage was down
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=3,
)
def process_model_version(version_id: str) -> str | None:
    """Computes the fingerprints of the files of a version of a model, and tells the API, which compares them with what
    was announced. Returns where the version ended, or None when there was nothing to do."""
    api, version = _backend(), uuid.UUID(version_id)
    files = api.claim_model_version(version)
    if files is None:
        return None
    try:
        found = [fingerprint(api, file) for file in files]
    except FileProblem as error:
        logger.warning("Model version %s cannot be read: %s", version, error)
        return api.model_version_failure(version, str(error))
    except Exception:
        api.model_version_release(version)  # not the file's fault: it is taken again by the retry
        raise
    return api.model_version_result(version, found)


@celery_app.task(
    name="models.resolve_code",  # the name the API queues it by
    bind=True,
    autoretry_for=(Exception,),  # the host was down: asked again later, with a growing delay
    retry_backoff=30,
    retry_backoff_max=3600,
    max_retries=8,
    rate_limit=settings.CODE_RATE_LIMIT,  # the public APIs limit the calls that have no token
)
def resolve_code(self, version_id: str) -> str | None:
    """Pins the code of a version of a model to a commit and tells the API. Returns where the code ended, or None when
    there was nothing to do. A repository that is not found (or private) is not a failure of the version: the link is
    kept as written, `unverified`."""
    api, version = _backend(), uuid.UUID(version_id)
    wanted = api.claim_code(version)
    if wanted is None:
        return None
    try:
        found = _lookup().resolve(wanted.url, wanted.ref, wanted.ref_kind)
    except CodeProblem as error:
        logger.warning("The code of version %s cannot be pinned: %s", version, error)
        return api.code_failure(version, str(error))
    except RateLimited as error:
        api.code_release(version)
        if error.wait:  # the host says when to come back
            raise self.retry(exc=error, countdown=min(error.wait + 1, 3600)) from error
        raise
    except Exception:
        api.code_release(version)  # not its fault: it is taken again by the retry
        raise
    if isinstance(found, Pinned):
        return api.code_pinned(version, found.sha)
    return api.code_unverified(version, found.reason)


@celery_app.task(
    name="datasets.convert_file",  # the name the API queues it by
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=3,
)
def convert_file(derivative_id: str) -> str | None:
    """Makes the Parquet copy of a tabular file and tells the API. Returns where the copy ended, or None when there was
    nothing to do. A copy that cannot be made never fails the dataset: the API goes on reading the original."""
    api, derivative = _backend(), uuid.UUID(derivative_id)
    copy = api.claim_copy(derivative)
    if copy is None:
        return None
    try:
        if copy.kind != "parquet":  # peaks, light video, summary of a series
            info = make_media_copy(api, copy)
            return api.copy_result(derivative, 0, [], info)
        rows, columns = make_copy(api, copy)
    except FileProblem as error:
        logger.warning("The copy %s cannot be made: %s", derivative, error)
        return api.copy_failure(derivative, str(error))
    except Exception:
        api.copy_release(derivative)  # not the file's fault: it is taken again by the retry
        raise
    return api.copy_result(derivative, rows, [{"name": column.name, "dtype": column.dtype} for column in columns])


@celery_app.task(
    name="models.evaluate",  # the name the API queues it by
    autoretry_for=(Exception,),  # what is not the data's fault: the API or the storage was down
    retry_backoff=True,
    retry_backoff_max=600,
    max_retries=3,
)
def evaluate(evaluation_id: str) -> str | None:
    """Computes the metrics of an evaluation from its predictions and the ground truth of the dataset, and tells the
    API, which keeps them. Returns where it ended, or None when there was nothing to do."""
    api, evaluation = _backend(), uuid.UUID(evaluation_id)
    job = api.claim_evaluation(evaluation)
    if job is None:
        return None
    try:
        computed = compute(api, job)
    except (EvaluationProblem, FileProblem) as error:
        logger.warning("Evaluation %s cannot be computed: %s", evaluation, error)
        return api.evaluation_failure(evaluation, str(error))
    except Exception:
        api.evaluation_release(evaluation)  # not the data's fault: it is taken again by the retry
        raise
    return api.evaluation_result(evaluation, computed.results, computed.items)


@celery_app.task(name="datasets.process_waiting")
def process_waiting() -> int:
    """Queues the jobs nobody is doing: the reading of versions (of datasets and of models), the pinning of code, the
    making of copies and the computing of evaluations. Returns how many."""
    api = _backend()
    versions, copies = api.waiting(), api.waiting_copies()
    models = api.waiting_model_versions()
    codes = api.waiting_code()
    evaluations = api.waiting_evaluations()
    for pending in evaluations:
        evaluate.apply_async(args=[str(pending)])
    for version in versions:
        process_version.apply_async(args=[str(version)])
    for model_version in models:
        process_model_version.apply_async(args=[str(model_version)])
    for code in codes:
        resolve_code.apply_async(args=[str(code)])
    for copy in copies:
        convert_file.apply_async(args=[str(copy)])
    return len(versions) + len(copies) + len(models) + len(codes) + len(evaluations)


@celery_app.task(name="datasets.expire_uploads")
def expire_uploads() -> int:
    """Gives up the uploads that took too long and frees what they had received. Returns how many."""
    return _backend().expire_uploads()


@celery_app.task(name="storage.collect")
def collect_storage() -> dict[str, int | bool]:
    """Asks the backend to collect the objects of the storage that nothing points to, pass after pass (each is bounded)
    until it has seen everything. The backend decides what is garbage and whether to delete it: this only asks."""
    api = _backend()
    totals: dict[str, int | bool] = {"passes": 0, "scanned": 0, "garbage_objects": 0, "deleted_objects": 0}
    after: str | None = None
    for _ in range(settings.COLLECT_MAX_PASSES):
        done = api.collect_storage(after)
        if not done["enabled"]:
            return {**totals, "enabled": False}
        if done["busy"]:  # another pass is running: this one is not needed
            return {**totals, "busy": True}
        totals["passes"] += 1
        for name in ("scanned", "garbage_objects", "deleted_objects"):
            totals[name] += done[name]
        after = done["next_after"]
        if after is None:
            break
    return totals
