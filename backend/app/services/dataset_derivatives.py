import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.models import DatasetFile, DatasetFileDerivative
from app.models.dataset_derivative import CONVERTERS, FAILED, PARQUET, PEAKS, PROCESSING, PROXY, READY, SUMMARY
from app.repositories.dataset_derivatives import DatasetDerivativeRepository
from app.services import tables
from app.services.errors import DerivativeNotFound, NotBeingProcessed
from app.storage import ObjectStore, PartInfo

logger = logging.getLogger(__name__)
GRACE = timedelta(minutes=2)
PARQUET_TYPE = "application/vnd.apache.parquet"


def params_hash(kind: str = PARQUET) -> str:
    """What a copy was made with. The same source, made the same way, is the same copy."""
    return hashlib.sha256(f"{kind}:{CONVERTERS[kind]}".encode()).hexdigest()


# What each kind of copy is called in the storage, and what it is.
SUFFIXES = {PARQUET: "parquet", PEAKS: "peaks", PROXY: "mp4", SUMMARY: "json"}
CONTENT_TYPES = {
    PARQUET: PARQUET_TYPE,
    PEAKS: "application/octet-stream",
    PROXY: "video/mp4",
    SUMMARY: "application/json",
}


@dataclass(frozen=True)
class ToConvert:
    """What the worker needs to make a copy: where the source is (a signed address), what it is and how big, and the
    size of the parts to send the copy in."""

    id: uuid.UUID
    source_url: str
    source_path: str
    source_size_bytes: int
    part_bytes: int
    kind: str = PARQUET


class DatasetDerivatives:
    """The copies of the tabular files in Parquet. The worker reads the source and writes the copy straight to the
    storage in parts; the API keeps the records, checks that the copy has as many rows as the source, and says when it
    can be read (the preview reads it instead of the whole csv or jsonl)."""

    def __init__(
        self,
        derivatives: DatasetDerivativeRepository,
        store: ObjectStore,
        *,
        min_bytes: int,
        max_bytes: int,
        part_bytes: int,
        summary_min_points: int = 20_000,
        max_attempts: int = 3,
        stale: timedelta = timedelta(minutes=30),
        signed_seconds: int = 3600,
    ) -> None:
        self._derivatives = derivatives
        self._store = store
        self._min_bytes = min_bytes
        self._max_bytes = max_bytes
        self._part_bytes = part_bytes
        self._summary_min_points = summary_min_points
        self._max_attempts = max_attempts
        self._stale = stale
        self._signed_seconds = signed_seconds

    def wanted(self, files: list[DatasetFile]) -> list[tuple[str, str, int]]:
        """The files of a version that deserve a copy: tabular, read, and big enough (and not too big)."""
        found: dict[str, tuple[str, str, int]] = {}
        for file in files:
            if tables.is_convertible(file.path) and file.rows and self._min_bytes <= file.size_bytes <= self._max_bytes:
                found.setdefault(file.storage_key, (file.storage_key, file.path, file.size_bytes))
        return list(found.values())

    def wanted_media(self, files: list[DatasetFile], *, series: bool) -> dict[str, list[tuple[str, str, int]]]:
        """The files of a version that need what a screen draws from: the peaks of a sound, a light copy of a video, a
        summary of a long series (`series`: the dataset is one of series). Once for each content."""
        found: dict[str, dict[str, tuple[str, str, int]]] = {PEAKS: {}, PROXY: {}, SUMMARY: {}}
        for file in files:
            item = (file.storage_key, file.path, file.size_bytes)
            if file.duration_s is not None and file.content_type.startswith("audio/"):
                found[PEAKS].setdefault(file.storage_key, item)
            elif file.duration_s is not None and file.content_type.startswith("video/"):
                found[PROXY].setdefault(file.storage_key, item)
            elif series and tables.is_data_file(file.path) and (file.rows or 0) >= self._summary_min_points:
                found[SUMMARY].setdefault(file.storage_key, item)
        return {kind: list(items.values()) for kind, items in found.items() if items}

    async def create_for(self, files: list[DatasetFile], *, series: bool = False) -> list[uuid.UUID]:
        """Makes the copies that are missing. Does not commit: the caller does, then queues the jobs."""
        created = await self._derivatives.create_missing(self.wanted(files), params_hash())
        for kind, items in self.wanted_media(files, series=series).items():
            created += await self._derivatives.create_missing(items, params_hash(kind), kind)
        return created

    # ---- reading

    async def ready_for(self, keys: list[str]) -> dict[str, DatasetFileDerivative]:
        return await self._derivatives.ready_for(keys, params_hash())

    async def ready_kind(self, keys: list[str], kind: str) -> dict[str, DatasetFileDerivative]:
        """The copies of a kind that are ready, by the storage key of their source."""
        return await self._derivatives.ready_for(keys, params_hash(kind), kind)

    # ---- for the worker

    async def claim(self, derivative_id: uuid.UUID) -> ToConvert | None:
        """Takes a copy in hand. None when it is not up for the taking (made, taken by another worker, unknown, or given
        up after too many attempts)."""
        derivative = await self._derivatives.claim(derivative_id, datetime.now(UTC) - self._stale)
        if derivative is None:
            return None
        if derivative.attempts > self._max_attempts:
            await self._give_up(derivative, "The copy was interrupted too many times")
            return None
        kind = derivative.kind
        key = f"derived/{kind}/{derivative.params_hash[:16]}/{derivative.source_storage_key}.{SUFFIXES[kind]}"
        if derivative.multipart_id:  # a worker that died left its parts
            await self._store.abort_multipart(derivative.storage_key or key, derivative.multipart_id)
        derivative.storage_key = key
        derivative.multipart_id = await self._store.create_multipart(key, CONTENT_TYPES[kind])
        await self._derivatives.commit()
        return ToConvert(
            id=derivative.id,
            source_url=await self._store.presign_get(
                derivative.source_storage_key, self._signed_seconds, internal=True
            ),
            source_path=derivative.source_path,
            source_size_bytes=derivative.source_size_bytes,
            part_bytes=self._part_bytes,
            kind=kind,
        )

    async def part_urls(self, derivative_id: uuid.UUID, numbers: list[int]) -> dict[int, str]:
        derivative = await self._held(derivative_id)
        assert derivative.storage_key and derivative.multipart_id  # set when it was claimed
        return {
            number: await self._store.presign_part(
                derivative.storage_key, derivative.multipart_id, number, self._signed_seconds, internal=True
            )
            for number in numbers
        }

    async def complete(
        self,
        derivative_id: uuid.UUID,
        rows: int,
        columns: list[tables.Column],
        details: dict[str, Any] | None = None,
    ) -> DatasetFileDerivative:
        """Puts the parts together and checks the copy: as many rows as the source. A copy that is not the same marks
        the copy `failed`, never the version: everything keeps working from the original."""
        derivative = await self._held(derivative_id)
        assert derivative.storage_key and derivative.multipart_id
        expected = (
            await self._derivatives.source_rows(derivative.source_storage_key) if derivative.kind == PARQUET else None
        )
        parts = [
            PartInfo(number=p.number, size=p.size, etag=p.etag)
            for p in await self._store.list_parts(derivative.storage_key, derivative.multipart_id)
        ]
        if not parts:
            return await self._give_up(derivative, "The worker sent no part")
        await self._store.complete_multipart(derivative.storage_key, derivative.multipart_id, parts)
        derivative.multipart_id = None
        info = await self._store.head(derivative.storage_key)
        if info is None:
            return await self._give_up(derivative, "The copy is not in the storage")
        if expected is not None and rows != expected:
            await self._store.delete(derivative.storage_key)
            return await self._give_up(derivative, f"The copy has {rows} rows, the file has {expected}")
        derivative.status, derivative.error = READY, None
        derivative.rows, derivative.size_bytes = rows, info.size
        derivative.columns = [{"name": c.name, "dtype": c.dtype} for c in columns]
        derivative.info = details or {}
        await self._derivatives.commit()
        return derivative

    async def fail(self, derivative_id: uuid.UUID, error: str) -> DatasetFileDerivative:
        derivative = await self._held(derivative_id)
        if derivative.multipart_id and derivative.storage_key:
            await self._store.abort_multipart(derivative.storage_key, derivative.multipart_id)
        return await self._give_up(derivative, error[:2000])

    async def release(self, derivative_id: uuid.UUID) -> None:
        await self._derivatives.release(derivative_id)

    async def waiting(self, limit: int = 100) -> list[uuid.UUID]:
        now = datetime.now(UTC)
        return await self._derivatives.waiting(older_than=now - GRACE, stale_before=now - self._stale, limit=limit)

    async def _held(self, derivative_id: uuid.UUID) -> DatasetFileDerivative:
        derivative = await self._derivatives.get_by_id(derivative_id)
        if derivative is None:
            raise DerivativeNotFound
        if derivative.status != PROCESSING:
            raise NotBeingProcessed
        return derivative

    async def _give_up(self, derivative: DatasetFileDerivative, error: str) -> DatasetFileDerivative:
        logger.warning("The copy of %s failed: %s", derivative.source_path, error)
        derivative.status, derivative.error, derivative.multipart_id = FAILED, error, None
        await self._derivatives.commit()
        return derivative
