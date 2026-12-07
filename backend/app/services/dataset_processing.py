import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.jobs import Jobs, NoJobs
from app.models import DatasetFile, DatasetSeries, DatasetVersion
from app.models.dataset_version import FAILED, PROCESSING, READY
from app.repositories.dataset_uploads import DatasetUploadRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.repositories.datasets import DatasetRepository
from app.services import tables
from app.services.dataset_derivatives import DatasetDerivatives
from app.services.errors import FingerprintMismatch, NotBeingProcessed, UnreadableDataFile, VersionNotFound
from app.storage import ObjectStore

logger = logging.getLogger(__name__)
MEDIA = ("image/", "audio/", "video/")
# The files the worker looks into for what they last: how long, how big the picture is.
TIMED = ("audio/", "video/")
# A version that has waited less than this is left alone: the job that was queued for it is probably about to start.
GRACE = timedelta(minutes=2)


@dataclass(frozen=True)
class FileToRead:
    """A file the worker has to read, and where to read it: an address of the storage, signed, short-lived."""

    id: uuid.UUID
    path: str
    size_bytes: int
    url: str
    needs_fingerprint: bool
    needs_rows: bool
    # A sound or a video that was not looked into yet; a file of a dataset of series that is not known as a series yet.
    needs_media: bool = False
    needs_series: bool = False


@dataclass(frozen=True)
class MediaFound:
    """What the worker found in a sound or a video."""

    duration_s: float
    sample_rate: int | None = None
    channels: int | None = None
    codec: str | None = None
    fps: float | None = None
    width: int | None = None
    height: int | None = None


@dataclass(frozen=True)
class SeriesFound:
    """What the worker found in a file read as a series: which column holds the time (if one does), from when to when,
    the step between two points when it is always the same, and which columns hold numbers."""

    value_columns: list[str]
    time_column: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    freq: str | None = None


@dataclass(frozen=True)
class FileRead:
    """What the worker found in a file. The size is what it received: it must be the one that was announced."""

    id: uuid.UUID
    size_bytes: int
    sha256: str | None = None
    rows: int | None = None
    columns: list[tables.Column] | None = None
    media: MediaFound | None = None
    series: SeriesFound | None = None


class DatasetProcessing:
    """What the worker asks of the API while it reads the files of a version. The worker reads (it downloads, counts,
    computes fingerprints); the API keeps the records: it takes the version in hand for one worker only, checks and
    writes what was found, makes the files that became duplicates point to one object, and says when it is `ready`.

    - `claim`: one worker at a time (a second call, a lost job sent again, gets nothing).
    - `complete`: what was read is written; a file that is not what was announced makes the version `failed`.
    - `fail`: the worker could not read a file, and it is the file's fault: the version is `failed` with the reason.
    - `release`: it could not, and it is not the file's fault (the storage was down): the version waits again."""

    def __init__(
        self,
        datasets: DatasetRepository,
        versions: DatasetVersionRepository,
        uploads: DatasetUploadRepository,
        store: ObjectStore,
        *,
        max_attempts: int = 3,
        stale: timedelta = timedelta(minutes=30),
        signed_seconds: int = 3600,
        derivatives: DatasetDerivatives | None = None,
        jobs: Jobs | None = None,
    ) -> None:
        self._datasets = datasets
        self._versions = versions
        self._uploads = uploads
        self._store = store
        self._max_attempts = max_attempts
        self._stale = stale
        self._signed_seconds = signed_seconds
        self._derivatives = derivatives
        self._jobs: Jobs = jobs or NoJobs()

    async def claim(self, version_id: uuid.UUID) -> list[FileToRead] | None:
        """Takes a version in hand and says what is to be read in it. None when it is not up for the taking (ready,
        being read by another worker, unknown, given up after too many attempts, or with nothing left to read)."""
        version = await self._versions.claim(version_id, datetime.now(UTC) - self._stale)
        if version is None:
            return None
        if version.attempts > self._max_attempts:
            await self._finish(version, FAILED, "The reading was interrupted too many times", set())
            return None
        files = await self._versions.files(version.id)
        lacking = await self._lacking_series(version, files)
        wanted = [
            f
            for f in files
            if self._needs_fingerprint(f) or self._needs_rows(f) or self._needs_media(f) or f.id in lacking
        ]
        if not wanted:  # everything was read in an earlier version
            await self._summarize(version, files)
            await self._finish(version, READY, None, set())
            return None
        return [
            FileToRead(
                id=file.id,
                path=file.path,
                size_bytes=file.size_bytes,
                url=await self._store.presign_get(file.storage_key, self._signed_seconds, internal=True),
                needs_fingerprint=self._needs_fingerprint(file),
                needs_rows=self._needs_rows(file),
                needs_media=self._needs_media(file),
                needs_series=file.id in lacking,
            )
            for file in wanted
        ]

    async def complete(self, version_id: uuid.UUID, read: list[FileRead]) -> DatasetVersion:
        """Writes what the worker found. The version ends `ready`, or `failed` when a file is not what it should be."""
        version = await self._held(version_id)
        found = {item.id: item for item in read}
        obsolete: set[str] = set()  # objects that became duplicates: deleted once the files point elsewhere
        files = await self._versions.files(version.id)
        lacking = await self._lacking_series(version, files)
        try:
            announced = await self._uploads.announced_fingerprints([f.id for f in files if f.sha256 is None])
            for file in files:
                await self._write(version, file, found.get(file.id), announced.get(file.id), obsolete)
                if file.id in lacking:
                    await self._write_series(version, file, found.get(file.id))
        except (UnreadableDataFile, FingerprintMismatch) as error:
            logger.warning("Dataset version %s cannot be read: %s", version.id, error)
            return await self._finish(version, FAILED, str(error), obsolete)
        await self._summarize(version, files)
        return await self._finish(version, READY, None, obsolete)

    async def fail(self, version_id: uuid.UUID, error: str) -> DatasetVersion:
        version = await self._held(version_id)
        return await self._finish(version, FAILED, error[:2000], set())

    async def release(self, version_id: uuid.UUID) -> None:
        await self._versions.release(version_id)

    async def waiting(self, limit: int = 100) -> list[uuid.UUID]:
        """The versions nobody is reading: the worker queues them again. Its safety net, when Redis lost a job or a
        worker died."""
        now = datetime.now(UTC)
        return await self._versions.waiting(older_than=now - GRACE, stale_before=now - self._stale, limit=limit)

    async def _held(self, version_id: uuid.UUID) -> DatasetVersion:
        version = await self._versions.get_by_id(version_id)
        if version is None:
            raise VersionNotFound
        if version.status != PROCESSING:
            raise NotBeingProcessed
        return version

    @staticmethod
    def _needs_fingerprint(file: DatasetFile) -> bool:
        return file.sha256 is None

    @staticmethod
    def _needs_rows(file: DatasetFile) -> bool:
        return tables.is_data_file(file.path) and file.rows is None

    @staticmethod
    def _needs_media(file: DatasetFile) -> bool:
        return file.content_type.startswith(TIMED) and file.duration_s is None

    async def _lacking_series(self, version: DatasetVersion, files: list[DatasetFile]) -> set[uuid.UUID]:
        """In a dataset of series, the files that are not known as a series yet. A file that was read in an earlier
        version (the same content) is known at once: its series is copied, the worker has nothing to do."""
        dataset = await self._datasets.get(version.dataset_id)
        if dataset is None or dataset.modality != "timeseries":
            return set()
        data = [f for f in files if tables.is_data_file(f.path)]
        known = await self._versions.series_of(version.id)
        missing = [f for f in data if f.id not in known]
        twins = await self._versions.series_twins({f.storage_key for f in missing if f.rows is not None})
        lacking: set[uuid.UUID] = set()
        for file in missing:
            twin = twins.get(file.storage_key)
            if twin is None:
                lacking.add(file.id)
                continue
            self._versions.add_series(
                DatasetSeries(
                    version_id=version.id,
                    file_id=file.id,
                    key=_key_of(file.path),
                    points=twin.points,
                    time_column=twin.time_column,
                    start=twin.start,
                    end=twin.end,
                    freq=twin.freq,
                    value_columns=twin.value_columns,
                )
            )
        if len(lacking) < len(missing):
            await self._versions.commit()
        return lacking

    async def _write_series(self, version: DatasetVersion, file: DatasetFile, read: FileRead | None) -> None:
        if read is None or read.series is None or file.rows is None:
            raise UnreadableDataFile(f"{file.path} was not read as a series")
        found = read.series
        if found.start is not None and found.end is not None and found.start > found.end:
            raise UnreadableDataFile(f"{file.path} ends before it starts")
        self._versions.add_series(
            DatasetSeries(
                version_id=version.id,
                file_id=file.id,
                key=_key_of(file.path),
                points=file.rows,
                time_column=found.time_column,
                start=found.start,
                end=found.end,
                freq=found.freq,
                value_columns=found.value_columns,
            )
        )
        await self._versions.flush()

    async def _finish(
        self, version: DatasetVersion, status: str, error: str | None, obsolete: set[str]
    ) -> DatasetVersion:
        version.status, version.error = status, error
        if status == READY:
            # The list shows what the latest version holds: a version that is not the latest changes nothing there.
            dataset = await self._datasets.get(version.dataset_id)
            if dataset is not None and dataset.version == version.number:
                dataset.rows = version.rows
        copies = await self._copies_wanted(version) if status == READY else []
        await self._versions.commit()
        for copy in copies:  # queued once the version is recorded, so the worker finds it
            await self._jobs.convert_file(copy)
        for key in obsolete:  # the files point to the other object now
            await self._store.delete(key)
        return version

    async def _copies_wanted(self, version: DatasetVersion) -> list[uuid.UUID]:
        """Makes the records of the Parquet copies the files of this version need (the big tabular ones)."""
        if self._derivatives is None:
            return []
        dataset = await self._datasets.get(version.dataset_id)
        series = dataset is not None and dataset.modality == "timeseries"
        return await self._derivatives.create_for(await self._versions.files(version.id), series=series)

    async def _write(
        self,
        version: DatasetVersion,
        file: DatasetFile,
        read: FileRead | None,
        announced: str | None,
        obsolete: set[str],
    ) -> None:
        needs_fingerprint, needs_rows = self._needs_fingerprint(file), self._needs_rows(file)
        needs_media = self._needs_media(file)
        if not (needs_fingerprint or needs_rows or needs_media):
            return
        if read is None:
            raise UnreadableDataFile(f"{file.path} was not read")
        if read.size_bytes != file.size_bytes:
            raise UnreadableDataFile(f"{file.path} is {read.size_bytes} bytes in the storage, not {file.size_bytes}")
        if needs_fingerprint:
            if not read.sha256:
                raise UnreadableDataFile(f"{file.path} has no fingerprint")
            await self._fingerprint(version, file, read.sha256, announced, obsolete)
        if needs_rows:
            if read.rows is None or read.columns is None:
                raise UnreadableDataFile(f"{file.path} was not counted")
            file.split, file.rows = tables.split_of(file.path), read.rows
            file.columns = [{"name": column.name, "dtype": column.dtype} for column in read.columns]
        if needs_media:
            if read.media is None:
                raise UnreadableDataFile(f"{file.path} was not looked into")
            found = read.media
            file.duration_s, file.sample_rate, file.channels, file.codec = (
                found.duration_s,
                found.sample_rate,
                found.channels,
                found.codec,
            )
            file.fps, file.width, file.height = found.fps, found.width, found.height

    async def _fingerprint(
        self, version: DatasetVersion, file: DatasetFile, computed: str, announced: str | None, obsolete: set[str]
    ) -> None:
        if announced is not None and announced != computed:
            raise FingerprintMismatch(f"{file.path} has the fingerprint {computed}, not {announced} as announced")
        file.sha256 = computed
        await self._versions.flush()
        twin = await self._versions.find_twin(version.dataset_id, computed, file.size_bytes, file.storage_key)
        if twin is not None:
            # The dataset holds this content already: one object is enough, and whoever pointed to the duplicate
            # points there now.
            obsolete.add(file.storage_key)
            await self._versions.repoint(file.storage_key, twin.storage_key)
            file.storage_key = twin.storage_key

    async def _summarize(self, version: DatasetVersion, files: list[DatasetFile]) -> None:
        """What the version holds: the rows of its data files, or else how many images, sounds and videos."""
        data = sorted((f for f in files if f.split is not None), key=lambda f: (_order(f.split), f.path))
        count = sum(f.rows or 0 for f in data) if data else sum(1 for f in files if f.content_type.startswith(MEDIA))
        version.rows = count
        # The preview shows the columns of the first file of the first part.
        version.columns = data[0].columns if data else []
        # The same columns as rows of a table, where someone who can edit the dataset says what each one should hold.
        await self._versions.set_columns(version.id, version.columns)


def _key_of(path: str) -> str:
    """The name of a series: the path of its file without the suffix."""
    head, _, tail = path.rpartition("/")
    stem = tail.rsplit(".", 1)[0] if "." in tail else tail
    return f"{head}/{stem}" if head else stem


def _order(split: str | None) -> int:
    order = ("train", "validation", "test")
    return order.index(split) if split in order else len(order)
