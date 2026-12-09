import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError

from app.jobs import Jobs, NoJobs
from app.models import Model, ModelFile, ModelVersion
from app.models.model_version import FAILED, PENDING, READY, UNRESOLVED
from app.repositories.model_versions import ModelVersionRepository
from app.repositories.models import ModelRepository
from app.services.actor import Actor
from app.services.code_reference import CodeReference, check_code_reference
from app.services.errors import (
    EmptyVersion,
    InvalidFilePath,
    ModelFileNotFound,
    ModelVersionNotFound,
    TooManyFiles,
    VersionFailed,
    VersionLabelTaken,
)
from app.services.model_access import ModelAccess
from app.services.model_contract import check_contract, check_hyperparameters, check_label
from app.services.paths import clean_path
from app.storage import ObjectStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VersionView:
    """A version with what depends on who looks at it."""

    version: ModelVersion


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
        jobs: Jobs | None = None,
    ) -> None:
        self._models = models
        self._versions = versions
        self._access = access
        self._store = store
        self._max_files = max_files
        self._signed_seconds = signed_seconds
        self._code_hosts = code_hosts
        self._jobs: Jobs = jobs or NoJobs()

    async def check_identity(
        self,
        model: Model,
        contract: dict | None,
        label: str | None,
        hyperparameters: dict | None,
    ) -> tuple[dict | None, str | None, dict | None]:
        """What a version says of itself, checked before anything is made: the contract (its task is one the model says
        it does), the label (free in this model) and the hyperparameters."""
        checked = check_label(label)
        if checked is not None and await self._versions.label_taken(model.id, checked):
            raise VersionLabelTaken
        return check_contract(contract, model.tasks), checked, check_hyperparameters(hyperparameters)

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
    ) -> ModelVersion:
        """A version that is only a link to the code (the files of the previous version are kept). It is made by a plain
        request: there is nothing to upload. Raises InvalidCodeReference, EmptyVersion if there is no code."""
        model = await self._access.get_editable(actor, owner, name)
        checked = self.check_code(code)
        if checked is None:
            raise EmptyVersion
        identity = await self.check_identity(model, contract, label, hyperparameters)
        return await self.record(actor, model, [], [], message, checked, identity=identity)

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
        identity: tuple[dict | None, str | None, dict | None] = (None, None, None),
    ) -> ModelVersion:
        """Makes the version from files that are already in the storage (the kept ones of the previous version and
        `added`), and commits. The caller takes the new objects back if this raises.

        Raises EmptyVersion when the version would hold neither a file nor a code reference."""
        await self._models.lock(model.id)  # one version at a time per model: the numbers follow each other
        _, kept = await self.plan(model, [file.path for file in added], remove)
        files = [*kept, *added]
        if not files and code is None:
            raise EmptyVersion
        number = await self._versions.next_number(model.id)
        version = ModelVersion(
            id=uuid.uuid4(),
            model_id=model.id,
            number=number,
            # A file nobody fingerprinted yet is read by a worker; a version without one has nothing to wait for.
            status=PENDING if any(file.sha256 is None for file in files) else READY,
            message=message,
            provenance=provenance,
            contract=identity[0],
            label=identity[1],
            hyperparameters=identity[2],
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
            model.version, model.size_bytes, model.updated_at = number, version.size_bytes, datetime.now(UTC)
            await self._versions.commit()
        except IntegrityError as error:
            await self._versions.rollback()
            if identity[1] is not None and "uq_model_versions_label" in str(error):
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

    # ---- reading

    @staticmethod
    def _view(version: ModelVersion, role: str | None) -> VersionView:  # noqa: ARG004 - the role may matter again
        return VersionView(version)

    async def _version_of(self, model: Model, number: int | None) -> ModelVersion:
        version = await (self._versions.latest(model.id) if number is None else self._versions.get(model.id, number))
        if version is None:
            raise ModelVersionNotFound
        return version

    async def view_of(self, actor: Actor, version: ModelVersion) -> VersionView:
        """A version of a model the person can see, as they see it."""
        model = await self._models.get(version.model_id)
        assert model is not None  # a version always has its model
        _, role = await self._access.get_readable_model(actor, model)
        return self._view(version, role)

    async def history(self, actor: Actor, owner: str, name: str) -> list[VersionView]:
        model, role = await self._access.get_readable(actor, owner, name)
        return [self._view(version, role) for version in await self._versions.history(model.id)]

    async def get(self, actor: Actor, owner: str, name: str, number: int | None) -> tuple[VersionView, list[ModelFile]]:
        """A version (the latest by default) and its files."""
        model, role = await self._access.get_readable(actor, owner, name)
        version = await self._version_of(model, number)
        return self._view(version, role), await self._versions.files(version.id)

    async def download(self, actor: Actor, owner: str, name: str, path: str, number: int | None) -> str:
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

    async def delete(self, actor: Actor, owner: str, name: str, number: int) -> None:
        """Deletes a version. The files that another version still holds are kept."""
        model = await self._access.get_editable(actor, owner, name)
        version = await self._version_of(model, number)
        keys = await self._versions.keys_of(version.id)
        kept = await self._versions.keys_kept_by_others(model.id, version.id, keys)
        await self._versions.delete(version.id)
        await self._versions.set_latest(model.id)
        await self._versions.commit()
        if gone := sorted(keys - kept):
            await self._store.delete_many(gone)
