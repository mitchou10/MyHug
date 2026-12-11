"""How the services of the datasets are put together. The routes and the worker build them the same way."""

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.jobs import Jobs, NoJobs
from app.repositories.annotations import AnnotationRepository
from app.repositories.collections import CollectionRepository
from app.repositories.dataset_derivatives import DatasetDerivativeRepository
from app.repositories.dataset_uploads import DatasetUploadRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.repositories.datasets import DatasetRepository
from app.repositories.interactive import InteractiveRepository
from app.repositories.model_aliases import ModelAliasRepository
from app.repositories.model_calls import ModelCallRepository
from app.repositories.model_evaluations import ModelEvaluationRepository
from app.repositories.model_runtimes import ModelRuntimeRepository
from app.repositories.model_uploads import ModelUploadRepository
from app.repositories.model_versions import ModelVersionRepository
from app.repositories.models import ModelRepository
from app.repositories.preannotations import PreannotationRepository
from app.repositories.preannotators import PreannotatorRepository
from app.repositories.storage_references import StorageReferenceRepository
from app.repositories.trainers import TrainerRepository
from app.repositories.trainings import TrainingRepository
from app.services.annotation_agreement import AnnotationAgreementService
from app.services.annotation_export import AnnotationExportService
from app.services.annotations import AnnotationService
from app.services.collections import CollectionService
from app.services.column_annotations import ColumnAnnotationService
from app.services.dataset_access import DatasetAccess
from app.services.dataset_derivatives import DatasetDerivatives
from app.services.dataset_members import DatasetMemberService
from app.services.dataset_processing import DatasetProcessing
from app.services.dataset_schema import DatasetSchemaService
from app.services.dataset_uploads import DatasetUploadService
from app.services.dataset_versions import DatasetVersionService
from app.services.datasets import DatasetService
from app.services.evaluation_processing import EvaluationProcessing
from app.services.image_files import ImageFiles
from app.services.interactive import InteractiveService
from app.services.model_access import ModelAccess
from app.services.model_aliases import ModelAliasService
from app.services.model_calls import ModelCallService
from app.services.model_code import ModelCodeResolution
from app.services.model_evaluations import ModelEvaluationService
from app.services.model_members import ModelMemberService
from app.services.model_processing import ModelProcessing
from app.services.model_runtimes import ModelRuntimeService
from app.services.model_serving import ModelServingService
from app.services.model_uploads import ModelUploadService
from app.services.model_versions import ModelVersionService
from app.services.models import ModelService
from app.services.preannotation_queue import PreannotationQueue
from app.services.preannotations import PreannotationService
from app.services.preannotators import PreannotatorService
from app.services.storage_garbage import StorageGarbage
from app.services.timed_files import TimedFiles
from app.services.trainers import TrainerService
from app.services.training_results import TrainingResultService
from app.services.trainings import TrainingService
from app.serving import RateLimiter, ServingClient
from app.storage import ObjectStore


def build_datasets(db: AsyncSession, store: ObjectStore) -> DatasetService:
    datasets = DatasetRepository(db)
    return DatasetService(
        datasets, DatasetAccess(datasets), DatasetVersionRepository(db), DatasetUploadRepository(db), store
    )


def build_dataset_members(db: AsyncSession) -> DatasetMemberService:
    datasets = DatasetRepository(db)
    return DatasetMemberService(datasets, DatasetAccess(datasets))


def build_model_evaluations(db: AsyncSession, store: ObjectStore, jobs: Jobs | None = None) -> ModelEvaluationService:
    models, datasets = ModelRepository(db), DatasetRepository(db)
    return ModelEvaluationService(
        ModelAccess(models),
        ModelEvaluationRepository(db),
        ModelVersionRepository(db),
        DatasetAccess(datasets),
        DatasetVersionRepository(db),
        store,
        jobs or NoJobs(),
        max_bytes=settings.EVALUATION_PREDICTIONS_MAX_BYTES,
        part_bytes=settings.UPLOAD_PART_BYTES,
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
        session=timedelta(hours=settings.UPLOAD_SESSION_HOURS),
        max_open=settings.EVALUATIONS_MAX_OPEN,
    )


def build_annotations(db: AsyncSession, store: ObjectStore) -> AnnotationService:
    datasets = DatasetRepository(db)
    versions = DatasetVersionRepository(db)
    return AnnotationService(
        DatasetAccess(datasets),
        datasets,
        AnnotationRepository(db),
        versions,
        build_dataset_versions(db, store, NoJobs()),
        PreannotationRepository(db),
        ImageFiles(versions, store),
        TimedFiles(versions, build_dataset_versions(db, store, NoJobs()), store),
        max_tasks=settings.ANNOTATION_TASKS_MAX,
    )


def build_annotation_exports(db: AsyncSession, store: ObjectStore) -> AnnotationExportService:
    versions = DatasetVersionRepository(db)
    return AnnotationExportService(
        build_annotations(db, store),
        AnnotationRepository(db),
        ImageFiles(versions, store),
        TimedFiles(versions, build_dataset_versions(db, store, NoJobs()), store),
        build_annotation_agreement(db, store),
    )


def build_annotation_agreement(db: AsyncSession, store: ObjectStore) -> AnnotationAgreementService:
    return AnnotationAgreementService(build_annotations(db, store), AnnotationRepository(db))


def build_column_annotations(db: AsyncSession, store: ObjectStore) -> ColumnAnnotationService:
    return ColumnAnnotationService(build_annotations(db, store), AnnotationRepository(db), DatasetVersionRepository(db))


def build_dataset_schema(db: AsyncSession) -> DatasetSchemaService:
    return DatasetSchemaService(DatasetAccess(DatasetRepository(db)), DatasetVersionRepository(db))


def build_evaluation_processing(db: AsyncSession, store: ObjectStore) -> EvaluationProcessing:
    return EvaluationProcessing(
        ModelEvaluationRepository(db),
        DatasetVersionRepository(db),
        store,
        max_attempts=settings.PROCESSING_MAX_ATTEMPTS,
        stale=timedelta(minutes=settings.PROCESSING_STALE_MINUTES),
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
    )


def build_dataset_versions(db: AsyncSession, store: ObjectStore, jobs: Jobs) -> DatasetVersionService:
    datasets = DatasetRepository(db)
    return DatasetVersionService(
        datasets,
        DatasetVersionRepository(db),
        DatasetAccess(datasets),
        store,
        max_bytes=settings.DATASET_FILE_MAX_BYTES,
        max_files=settings.DATASET_VERSION_MAX_FILES,
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
        jobs=jobs,
        derivatives=build_dataset_derivatives(db, store),
    )


def build_dataset_uploads(db: AsyncSession, store: ObjectStore, jobs: Jobs) -> DatasetUploadService:
    datasets = DatasetRepository(db)
    return DatasetUploadService(
        datasets,
        DatasetUploadRepository(db),
        build_dataset_versions(db, store, jobs),
        DatasetAccess(datasets),
        store,
        max_bytes=settings.DATASET_UPLOAD_MAX_BYTES,
        max_files=settings.DATASET_VERSION_MAX_FILES,
        part_bytes=settings.UPLOAD_PART_BYTES,
        session=timedelta(hours=settings.UPLOAD_SESSION_HOURS),
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
        jobs=jobs,
    )


def build_dataset_derivatives(db: AsyncSession, store: ObjectStore) -> DatasetDerivatives:
    return DatasetDerivatives(
        DatasetDerivativeRepository(db),
        store,
        min_bytes=settings.DERIVATIVE_MIN_BYTES,
        max_bytes=settings.DERIVATIVE_MAX_SOURCE_BYTES,
        part_bytes=settings.DERIVATIVE_PART_BYTES,
        max_attempts=settings.PROCESSING_MAX_ATTEMPTS,
        stale=timedelta(minutes=settings.PROCESSING_STALE_MINUTES),
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
    )


def build_dataset_processing(db: AsyncSession, store: ObjectStore, jobs: Jobs | None = None) -> DatasetProcessing:
    return DatasetProcessing(
        DatasetRepository(db),
        DatasetVersionRepository(db),
        DatasetUploadRepository(db),
        store,
        max_attempts=settings.PROCESSING_MAX_ATTEMPTS,
        stale=timedelta(minutes=settings.PROCESSING_STALE_MINUTES),
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
        derivatives=build_dataset_derivatives(db, store),
        jobs=jobs,
    )


def garbage_grace() -> timedelta:
    """How old an object must be to be garbage: longer than an upload session, whatever is configured."""
    return timedelta(hours=max(settings.STORAGE_GC_GRACE_HOURS, settings.UPLOAD_SESSION_HOURS + 12))


def build_storage_garbage(db: AsyncSession, store: ObjectStore) -> StorageGarbage:
    return StorageGarbage(
        StorageReferenceRepository(db),
        store,
        grace=garbage_grace(),
        max_scanned=settings.STORAGE_GC_MAX_SCANNED,
        max_deletions=settings.STORAGE_GC_MAX_DELETIONS,
        check_rows=settings.STORAGE_GC_CHECK_ROWS,
    )


def build_collections(db: AsyncSession) -> CollectionService:
    return CollectionService(
        CollectionRepository(db), DatasetAccess(DatasetRepository(db)), ModelAccess(ModelRepository(db))
    )


def build_models(db: AsyncSession, store: ObjectStore) -> ModelService:
    models = ModelRepository(db)
    return ModelService(models, ModelAccess(models), store, code_hosts=settings.MODEL_CODE_HOSTS)


def build_model_members(db: AsyncSession) -> ModelMemberService:
    models = ModelRepository(db)
    return ModelMemberService(models, ModelAccess(models))


def build_model_versions(db: AsyncSession, store: ObjectStore, jobs: Jobs | None = None) -> ModelVersionService:
    models = ModelRepository(db)
    return ModelVersionService(
        models,
        ModelVersionRepository(db),
        ModelAccess(models),
        store,
        max_files=settings.MODEL_VERSION_MAX_FILES,
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
        code_hosts=settings.MODEL_CODE_HOSTS,
        datasets=DatasetAccess(DatasetRepository(db)),
        dataset_versions=DatasetVersionRepository(db),
        aliases=ModelAliasRepository(db),
        annotations=AnnotationRepository(db),
        jobs=jobs,
    )


def build_model_aliases(db: AsyncSession) -> ModelAliasService:
    models = ModelRepository(db)
    return ModelAliasService(ModelAccess(models), ModelAliasRepository(db), ModelVersionRepository(db))


def build_model_runtimes(db: AsyncSession) -> ModelRuntimeService:
    models = ModelRepository(db)
    return ModelRuntimeService(
        ModelAccess(models), ModelRuntimeRepository(db), ModelVersionRepository(db), ModelCallRepository(db)
    )


def build_model_calls(db: AsyncSession) -> ModelCallService:
    models = ModelRepository(db)
    return ModelCallService(
        ModelAccess(models), ModelCallRepository(db), ModelRuntimeRepository(db), ModelVersionRepository(db)
    )


def build_model_uploads(db: AsyncSession, store: ObjectStore, jobs: Jobs | None = None) -> ModelUploadService:
    models = ModelRepository(db)
    return ModelUploadService(
        models,
        ModelUploadRepository(db),
        build_model_versions(db, store, jobs),
        ModelAccess(models),
        store,
        max_bytes=settings.MODEL_FILE_MAX_BYTES,
        max_files=settings.MODEL_VERSION_MAX_FILES,
        part_bytes=settings.UPLOAD_PART_BYTES,
        session=timedelta(hours=settings.UPLOAD_SESSION_HOURS),
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
    )


def build_model_processing(db: AsyncSession, store: ObjectStore) -> ModelProcessing:
    return ModelProcessing(
        ModelVersionRepository(db),
        ModelUploadRepository(db),
        store,
        max_attempts=settings.PROCESSING_MAX_ATTEMPTS,
        stale=timedelta(minutes=settings.PROCESSING_STALE_MINUTES),
        signed_seconds=settings.SIGNED_ADDRESS_SECONDS,
    )


def build_model_code(db: AsyncSession) -> ModelCodeResolution:
    return ModelCodeResolution(
        ModelVersionRepository(db),
        hosts=settings.MODEL_CODE_HOSTS,
        max_attempts=settings.PROCESSING_MAX_ATTEMPTS,
        stale=timedelta(minutes=settings.PROCESSING_STALE_MINUTES),
    )


def build_model_serving(db: AsyncSession, client: ServingClient, limiter: RateLimiter) -> ModelServingService:
    models = ModelRepository(db)
    return ModelServingService(
        models,
        ModelAccess(models),
        client,
        limiter,
        build_model_calls(db),
        origins=settings.MODEL_SERVING_ORIGINS,
        rate_per_minute=settings.SERVING_RATE_PER_MINUTE,
    )


def build_trainers(db: AsyncSession) -> TrainerService:
    return TrainerService(TrainerRepository(db), DatasetAccess(DatasetRepository(db)))


def build_trainings(db: AsyncSession, store: ObjectStore) -> TrainingService:
    return TrainingService(
        build_annotations(db, store),
        AnnotationRepository(db),
        TrainingRepository(db),
        build_trainers(db),
        DatasetVersionRepository(db),
        store,
        ModelRepository(db),
        ModelAccess(ModelRepository(db)),
    )


def build_training_results(db: AsyncSession, store: ObjectStore, jobs: Jobs | None = None) -> TrainingResultService:
    models = ModelRepository(db)
    return TrainingResultService(
        build_trainings(db, store),
        build_annotations(db, store),
        AnnotationRepository(db),
        models,
        ModelVersionRepository(db),
        build_models(db, store),
        ModelAccess(models),
        build_model_uploads(db, store, jobs),
        ModelUploadRepository(db),
        ModelEvaluationRepository(db),
        store,
        jobs or NoJobs(),
    )


def build_preannotators(db: AsyncSession) -> PreannotatorService:
    return PreannotatorService(PreannotatorRepository(db), DatasetAccess(DatasetRepository(db)))


def build_preannotation_queue(db: AsyncSession, store: ObjectStore) -> PreannotationQueue:
    return PreannotationQueue(
        build_annotations(db, store),
        AnnotationRepository(db),
        build_preannotations(db, store),
        PreannotationRepository(db),
        build_preannotators(db),
        DatasetVersionRepository(db),
        ModelAccess(ModelRepository(db)),
        ModelVersionRepository(db),
    )


def build_interactive(db: AsyncSession, store: ObjectStore) -> InteractiveService:
    return InteractiveService(
        build_annotations(db, store),
        AnnotationRepository(db),
        InteractiveRepository(db),
        build_preannotators(db),
        PreannotatorRepository(db),
    )


def build_preannotations(db: AsyncSession, store: ObjectStore) -> PreannotationService:
    return PreannotationService(
        build_annotations(db, store),
        AnnotationRepository(db),
        PreannotationRepository(db),
        DatasetVersionRepository(db),
    )
