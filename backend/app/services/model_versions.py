import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError

from app.jobs import Jobs, NoJobs
from app.models import Model, ModelEvaluation, ModelFile, ModelVersion
from app.models.model_version import CODE, ENDPOINT, FAILED, PENDING, READY, SERVED, UNRESOLVED, WEIGHTS
from app.repositories.annotations import AnnotationRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.repositories.model_aliases import ModelAliasRepository
from app.repositories.model_versions import ModelVersionRepository
from app.repositories.models import LinkRow, ModelRepository
from app.services.actor import Actor
from app.services.code_reference import CodeReference, check_code_reference
from app.services.dataset_access import DatasetAccess
from app.services.errors import (
    DatasetNotFound,
    EmptyVersion,
    InvalidContract,
    InvalidFilePath,
    InvalidTrainedOn,
    ModelFileNotFound,
    ModelVersionNotFound,
    TooManyFiles,
    VersionFailed,
    VersionHasAlias,
    VersionLabelTaken,
)
from app.services.model_access import ModelAccess
from app.services.model_contract import Identity, check_contract, check_hyperparameters, check_label
from app.services.paths import clean_path
from app.storage import ObjectStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VersionView:
    """A version with what depends on who looks at it."""

    version: ModelVersion
    # The datasets it was trained on, each with whether the person may know which one it is.
    datasets: "list[LinkRow]" = field(default_factory=list)
    # The evaluation that holds the headline of the version, if it has one.
    headline: "ModelEvaluation | None" = None


def new_file(model_id: uuid.UUID, file_id: uuid.UUID) -> str:
    """Where the content of a file of a model is in the storage. The id is the one of the file, so two uploads never
    meet; a file that does not change from one version to the next keeps its key."""
    return f"models/{model_id}/files/{file_id}"


class ModelVersionService:
    """The versions of a model: make one (files, a link to the code, or both), list, read, download and delete them.

    A version is a snapshot: the files of the previous one, with some added or replaced and some taken out. Its code is
    written on it and is not inherited."""

    def __init__(
        self,
        models: ModelRepository,
        versions: ModelVersionRepository,
        access: ModelAccess,
        store: ObjectStore,
        *,
        max_files: int,
        signed_seconds: int,
        code_hosts: list[str],
        datasets: DatasetAccess,
        dataset_versions: DatasetVersionRepository,
        aliases: ModelAliasRepository,
        annotations: AnnotationRepository,
        jobs: Jobs | None = None,
    ) -> None:
        self._annotations = annotations
        self._aliases = aliases
        self._datasets = datasets
        self._dataset_versions = dataset_versions
        self._models = models
        self._versions = versions
        self._access = access
        self._store = store
        self._max_files = max_files
        self._signed_seconds = signed_seconds
        self._code_hosts = code_hosts
        self._jobs: Jobs = jobs or NoJobs()

    async def check_trained_on(self, actor: Actor, given: list[dict]) -> list[dict]:
        """The datasets a version says it was trained on, as they are kept: each one is a dataset the person can read,
        and its version exists. What is wrong is refused before anything is made."""
        out: list[dict] = []
        for item in given:
            owner, _, name = item["dataset"].partition("/")
            try:
                dataset, _ = await self._datasets.get_readable(actor, owner, name)
            except DatasetNotFound:
                raise InvalidTrainedOn(f"The dataset {item['dataset']} does not exist, or you cannot read it") from None
            number = item.get("version")
            if number is not None and await self._dataset_versions.get(dataset.id, number) is None:
                raise InvalidTrainedOn(f"The dataset {item['dataset']} has no version {number}")
            task, annotation = item.get("task"), None
            if item.get("annotation"):
                found = {t.name: t for t in await self._annotations.tasks_of(dataset.id)}.get(item["annotation"])
                if found is None:
                    raise InvalidTrainedOn(f"The dataset {item['dataset']} has no annotation {item['annotation']!r}")
                if task is not None and task != found.type:
                    raise InvalidTrainedOn(
                        f"The annotation {found.name!r} is a {found.type}, not a {task}: say one or the other"
                    )
                task, annotation = found.type, found
            out.append(
                {
                    "annotation_id": str(annotation.id) if annotation else None,
                    "annotation": annotation.name if annotation else None,
                    "dataset_id": str(dataset.id),
                    "address": f"{dataset.owner}/{dataset.name}".lower(),
                    "dataset_version": number,
                    "split": item.get("split"),
                    "task": task,
                    "rows": item.get("rows"),
                    "role": item.get("role", "train"),
                    "private": dataset.visibility == "private",
                }
            )
        return out

    async def check_identity(
        self,
        actor: Actor,
        model: Model,
        contract: dict | None,
        label: str | None,
        hyperparameters: dict | None,
        trained_on: list[dict] | None = None,
    ) -> Identity:
        """What a version says of itself, checked before anything is made: the contract (its task is one the model says
        it does), the label (free in this model) and the hyperparameters."""
        checked = check_label(label)
        if checked is not None and await self._versions.label_taken(model.id, checked):
            raise VersionLabelTaken
        return Identity(
            check_contract(contract, model.tasks),
            checked,
            check_hyperparameters(hyperparameters),
            await self.check_trained_on(actor, trained_on or []),
        )

    def check_code(self, code: dict | None) -> CodeReference | None:
        """The code reference of a request, checked. Raises InvalidCodeReference."""
        if not code:
            return None
        return check_code_reference(
            code.get("url") or "",
            ref=code.get("ref"),
            ref_kind=code.get("ref_kind"),
            path=code.get("path"),
            entrypoint=code.get("entrypoint"),
            hosts=self._code_hosts,
        )

    # ---- making a version

    async def create_code_version(
        self,
        actor: Actor,
        owner: str,
        name: str,
        *,
        code: dict | None,
        message: str,
        contract: dict | None = None,
        label: str | None = None,
        hyperparameters: dict | None = None,
        trained_on: list[dict] | None = None,
        stands_on: str | None = None,
    ) -> ModelVersion:
        """A version that is only a link to the code (the files of the previous version are kept). It is made by a plain
        request: there is nothing to upload. Raises InvalidCodeReference, EmptyVersion if there is no code.

        With no code, a version may say what it stands on (`endpoint` or `served`): it then holds no file, and it needs
        a contract, since the contract is all that says how to call it."""
        model = await self._access.get_editable(actor, owner, name)
        checked = self.check_code(code)
        remove: list[str] = []
        if checked is None:
            if stands_on not in (ENDPOINT, SERVED):
                raise EmptyVersion
            if not contract:
                raise InvalidContract(
                    f"A version that stands on `{stands_on}` needs a contract: it says how to call it"
                )
            previous = await self._versions.latest(model.id)
            remove = [f.path for f in await self._versions.files(previous.id)] if previous else []
        elif stands_on is not None:
            raise InvalidContract("`stands_on` is for a version with no code and no file")
        identity = await self.check_identity(actor, model, contract, label, hyperparameters, trained_on)
        return await self.record(actor, model, [], remove, message, checked, identity=identity, stands_on=stands_on)

    async def plan(
        self, model: Model, paths: list[str], remove: list[str]
    ) -> tuple[ModelVersion | None, list[ModelFile]]:
        """The latest version, and the files of it that the next one keeps: not the ones taken out, not the ones that
        are replaced. Raises ModelFileNotFound for a path to remove that is not there, and TooManyFiles."""
        previous = await self._versions.latest(model.id)
        before = await self._versions.files(previous.id) if previous else []
        removed = {clean_path(path) for path in remove}
        if missing := sorted(removed - {file.path for file in before}):
            raise ModelFileNotFound(f"Cannot remove {missing[0]}: it is not in the model")
        replaced = set(paths)
        kept = [file for file in before if file.path not in removed and file.path not in replaced]
        if len(kept) + len(paths) > self._max_files:
            raise TooManyFiles
        return previous, kept

    async def get_by_id(self, version_id: uuid.UUID) -> ModelVersion | None:
        return await self._versions.get_by_id(version_id)

    async def find_stored(self, model: Model, sha256: str, size: int) -> ModelFile | None:
        return await self._versions.find_stored(model.id, sha256, size)

    async def record(
        self,
        actor: Actor,
        model: Model,
        added: list[ModelFile],
        remove: list[str],
        message: str,
        code: CodeReference | None,
        provenance: dict | None = None,
        identity: Identity | None = None,
        stands_on: str | None = None,
    ) -> ModelVersion:
        """Makes the version from files that are already in the storage (the kept ones of the previous version and
        `added`), and commits. The caller takes the new objects back if this raises.

        Raises EmptyVersion when the version would hold neither a file nor a code reference."""
        await self._models.lock(model.id)  # one version at a time per model: the numbers follow each other
        _, kept = await self.plan(model, [file.path for file in added], remove)
        files = [*kept, *added]
        if not files and code is None and stands_on not in (ENDPOINT, SERVED):
            raise EmptyVersion
        identity = identity or Identity()
        number = await self._versions.next_number(model.id)
        version = ModelVersion(
            id=uuid.uuid4(),
            model_id=model.id,
            number=number,
            # A file nobody fingerprinted yet is read by a worker; a version without one has nothing to wait for.
            status=PENDING if any(file.sha256 is None for file in files) else READY,
            message=message,
            provenance=provenance,
            stands_on=WEIGHTS if files else CODE if code is not None else (stands_on or WEIGHTS),
            contract=identity.contract,
            label=identity.label,
            hyperparameters=identity.hyperparameters,
            size_bytes=sum(file.size_bytes for file in files),
            created_by=actor.user_id,
            created_by_username=actor.username,
        )
        if code is not None:
            version.code_url, version.code_ref, version.code_ref_kind = code.url, code.ref, code.ref_kind
            version.code_path, version.entrypoint, version.code_state = code.path, code.entrypoint, UNRESOLVED
        rows = [
            ModelFile(
                id=file.id if file in added else uuid.uuid4(),
                path=file.path,
                size_bytes=file.size_bytes,
                sha256=file.sha256,
                content_type=file.content_type,
                storage_key=file.storage_key,
            )
            for file in files
        ]
        try:
            self._versions.add(version)
            await self._versions.flush()
            for row in rows:
                row.version_id = version.id
                self._versions.add_file(row)
            self._models.add_links(version.id, identity.trained_on)
            model.version, model.size_bytes, model.updated_at = number, version.size_bytes, datetime.now(UTC)
            await self._versions.commit()
        except IntegrityError as error:
            await self._versions.rollback()
            if identity.label is not None and "uq_model_versions_label" in str(error):
                raise VersionLabelTaken from error  # somebody took it a moment ago
            raise
        except Exception:
            await self._versions.rollback()
            raise
        # Queued once the version is recorded, so that the worker finds it.
        if version.status == PENDING:
            await self._jobs.process_model_version(version.id)  # the files are fingerprinted by the worker
        if code is not None:
            await self._jobs.resolve_code(version.id)  # the reference is pinned to a commit
        return version

    async def models_trained_on(
        self, actor: Actor, owner: str, name: str, annotation: str | None = None
    ) -> list[tuple]:
        """The versions that list this dataset, of the models the person may see. The dataset must be readable."""
        dataset, _ = await self._datasets.get_readable(actor, owner, name)
        return await self._models.models_trained_on(dataset.id, actor.user_id, actor.is_admin, annotation)

    # ---- reading

    async def _views(self, actor: Actor, versions: list[ModelVersion]) -> list[VersionView]:
        """The versions as the person sees them: the datasets they were trained on, with a private one that the person
        cannot read told only as "a private dataset"."""
        links = await self._models.links_of([v.id for v in versions], actor.user_id, actor.is_admin)
        headlines = await self._models.headlines_of([v.id for v in versions])
        return [VersionView(v, links.get(v.id, []), headlines.get(v.id)) for v in versions]

    async def _version_of(self, model: Model, number: int | str | None) -> ModelVersion:
        """A version by its number, an alias, `latest` or nothing (the latest)."""
        version = await self._versions.resolve(model.id, number)
        if version is None:
            raise ModelVersionNotFound
        return version

    async def view_of(self, actor: Actor, version: ModelVersion) -> VersionView:
        """A version of a model the person can see, as they see it."""
        model = await self._models.get(version.model_id)
        assert model is not None  # a version always has its model
        await self._access.get_readable_model(actor, model)
        return (await self._views(actor, [version]))[0]

    async def history(self, actor: Actor, owner: str, name: str) -> list[VersionView]:
        model, _ = await self._access.get_readable(actor, owner, name)
        return await self._views(actor, await self._versions.history(model.id))

    async def get(
        self, actor: Actor, owner: str, name: str, number: int | str | None
    ) -> tuple[VersionView, list[ModelFile]]:
        """A version (the latest by default) and its files."""
        model, _ = await self._access.get_readable(actor, owner, name)
        version = await self._version_of(model, number)
        return (await self._views(actor, [version]))[0], await self._versions.files(version.id)

    async def download(self, actor: Actor, owner: str, name: str, path: str, number: int | str | None) -> str:
        """The signed address from which to download a file: it goes from the storage to the browser, not through the
        API. Counts a download. A version whose files did not pass the checks is not given."""
        model, _ = await self._access.get_readable(actor, owner, name)
        version = await self._version_of(model, number)
        if version.status == FAILED:
            raise VersionFailed
        try:
            clean = clean_path(path)
        except InvalidFilePath:
            raise ModelFileNotFound from None
        file = await self._versions.file(version.id, clean)
        if file is None or await self._store.head(file.storage_key) is None:
            raise ModelFileNotFound
        await self._versions.count_downloads(model.id)
        await self._versions.commit()
        return await self._store.presign_get(file.storage_key, self._signed_seconds, file.path.rsplit("/", 1)[-1])

    # ---- deleting

    async def delete(self, actor: Actor, owner: str, name: str, number: int | str) -> None:
        """Deletes a version. The files that another version still holds are kept. A version that an alias points to
        stays: the alias has to be moved first (the error says which one)."""
        model = await self._access.get_editable(actor, owner, name)
        version = await self._version_of(model, number)
        if pointed := await self._aliases.pointing_to(version.id):
            raise VersionHasAlias(f"Version {version.number} is pointed to by: {', '.join(pointed)}. Move them first")
        keys = await self._versions.keys_of(version.id)
        kept = await self._versions.keys_kept_by_others(model.id, version.id, keys)
        await self._versions.delete(version.id)
        await self._versions.set_latest(model.id)
        await self._versions.commit()
        if gone := sorted(keys - kept):
            await self._store.delete_many(gone)
