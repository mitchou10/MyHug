from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs import NoJobs
from app.models import DatasetFile, DatasetFileDerivative, DatasetSeries, DatasetVersion
from app.repositories.dataset_versions import DatasetVersionRepository
from app.services.dataset_processing import FileRead, MediaFound, SeriesFound
from app.services.dataset_versions import NamedUpload
from app.services.errors import UnreadableDataFile
from app.services.factory import build_dataset_derivatives, build_dataset_processing, build_dataset_versions
from tests.conftest import MemoryStore
from tests.reading import Reader
from tests.services.test_dataset_services import ADA, FIELDS, service, versions

CSV = b"time,temp,note\n2026-01-01T00:00:00Z,1.5,a\n2026-01-01T01:00:00Z,2.5,b\n2026-01-01T02:00:00Z,3.5,c\n"


async def send(db: AsyncSession, store: MemoryStore, modality: str, *files: tuple[str, bytes]) -> DatasetVersion:
    """A dataset of this modality and a version of it with these files: sent, not read."""
    await service(db).create(ADA, name="media", **{**FIELDS, "modality": modality})
    uploads = [NamedUpload(path=path, data=data) for path, data in files]
    return await versions(db, store).create(ADA, "ada", "media", uploads=uploads, remove=[], message="")


async def files_of(db: AsyncSession, version: DatasetVersion) -> list[DatasetFile]:
    return await DatasetVersionRepository(db).files(version.id)


async def derivatives(db: AsyncSession) -> list[tuple[str, str]]:
    found = (await db.execute(select(DatasetFileDerivative))).scalars()
    return sorted((c.kind, c.source_path) for c in found)


# ---- sounds and videos


async def test_the_worker_says_how_long_a_sound_and_a_video_are(db: AsyncSession) -> None:
    store = MemoryStore()
    version = await send(db, store, "audio", ("a.wav", b"RIFF-a"), ("b.mp4", b"video-b"), ("notes.txt", b"hello"))
    done = await Reader(db, store).process(version.id)
    assert done is not None and done.status == "ready"
    sound, video, text = await files_of(db, version)
    assert (sound.duration_s, sound.sample_rate, sound.channels, sound.codec) == (2.5, 44100, 1, "pcm_s16le")
    assert (video.duration_s, video.fps, video.width, video.height, video.codec) == (2.5, 25.0, 640, 360, "aac")
    assert (text.duration_s, text.fps, text.width) == (None, None, None)  # a text is not looked into


async def test_a_sound_that_was_not_looked_into_fails_the_version(db: AsyncSession) -> None:
    store = MemoryStore()
    version = await send(db, store, "audio", ("a.wav", b"RIFF-a"))
    processing = build_dataset_processing(db, store)
    (file,) = await processing.claim(version.id) or []
    assert file.needs_media and not file.needs_series
    done = await processing.complete(version.id, [FileRead(file.id, file.size_bytes, sha256="a" * 64)])
    assert done.status == "failed" and "was not looked into" in (done.error or "")


async def test_a_file_that_did_not_change_keeps_what_was_found_and_is_not_looked_into_again(db: AsyncSession) -> None:
    store = MemoryStore()
    first = await send(db, store, "audio", ("a.wav", b"RIFF-a"))
    await Reader(db, store).process(first.id)
    second = await versions(db, store).create(
        ADA, "ada", "media", uploads=[NamedUpload(path="b.wav", data=b"RIFF-b")], remove=[], message=""
    )
    processing = build_dataset_processing(db, store)
    asked = await processing.claim(second.id) or []
    assert [(f.path, f.needs_media) for f in asked] == [("b.wav", True)]  # only the new one
    kept = next(f for f in await files_of(db, second) if f.path == "a.wav")
    assert (kept.duration_s, kept.sample_rate) == (2.5, 44100)


async def test_the_peaks_of_a_sound_and_the_proxy_of_a_video_are_asked_when_the_version_is_ready(
    db: AsyncSession,
) -> None:
    store = MemoryStore()
    version = await send(db, store, "video", ("a.wav", b"RIFF-a"), ("b.mp4", b"video-b"), ("c.mp4", b"video-b"))
    await Reader(db, store).process(version.id)
    # The same content twice is one copy.
    assert await derivatives(db) == [("peaks", "a.wav"), ("proxy", "b.mp4")]
    assert {c.status for c in (await db.execute(select(DatasetFileDerivative))).scalars()} == {"pending"}


async def test_a_copy_of_media_is_made_like_any_copy_and_says_what_it_holds(db: AsyncSession) -> None:
    store = MemoryStore()
    version = await send(db, store, "audio", ("a.wav", b"RIFF-a"))
    await Reader(db, store).process(version.id)
    (copy,) = (await db.execute(select(DatasetFileDerivative))).scalars()
    service_ = build_dataset_derivatives(db, store)
    claimed = await service_.claim(copy.id)
    assert claimed is not None and claimed.kind == "peaks"
    store.receive((await service_.part_urls(copy.id, [1]))[1], b"\x00\x01peaks")
    done = await service_.complete(copy.id, 0, [], {"levels": [{"samples_per_peak": 64, "peaks": 3}]})
    assert (done.status, done.size_bytes, done.info) == ("ready", 7, {"levels": [{"samples_per_peak": 64, "peaks": 3}]})
    assert done.storage_key and done.storage_key.endswith(".peaks") and "/peaks/" in done.storage_key
    # The listing says the sound is prepared.
    prepared = await build_dataset_versions(db, store, NoJobs()).prepared(await files_of(db, version))
    assert prepared == {"a.wav": True}


# ---- series


async def test_a_file_of_a_dataset_of_series_is_a_series(db: AsyncSession) -> None:
    store = MemoryStore()
    version = await send(db, store, "timeseries", ("store-01/a12.csv", CSV), ("README.md", b"# x"))
    reader = Reader(db, store)
    reader.series["store-01/a12.csv"] = SeriesFound(
        ["temp"], "time", datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, 2, tzinfo=UTC), "PT1H"
    )
    done = await reader.process(version.id)
    assert done is not None and done.status == "ready"
    (series,) = (await db.execute(select(DatasetSeries))).scalars()
    assert (series.key, series.points, series.time_column, series.freq) == ("store-01/a12", 3, "time", "PT1H")
    assert (series.start, series.end, series.value_columns) == (
        datetime(2026, 1, 1, tzinfo=UTC),
        datetime(2026, 1, 1, 2, tzinfo=UTC),
        ["temp"],
    )


async def test_a_series_without_a_time_is_counted_by_its_points(db: AsyncSession) -> None:
    store = MemoryStore()
    version = await send(db, store, "timeseries", ("a.csv", b"v,w\n1,2\n3,4\n"))
    await Reader(db, store).process(version.id)
    (series,) = (await db.execute(select(DatasetSeries))).scalars()
    assert (series.key, series.points, series.time_column, series.start, series.freq) == ("a", 2, None, None, None)
    assert series.value_columns == ["v", "w"]


async def test_a_series_of_the_same_content_is_not_read_again_in_another_version(db: AsyncSession) -> None:
    store = MemoryStore()
    first = await send(db, store, "timeseries", ("a.csv", CSV))
    await Reader(db, store).process(first.id)
    second = await versions(db, store).create(
        ADA, "ada", "media", uploads=[NamedUpload(path="b.csv", data=b"v\n1\n")], remove=[], message=""
    )
    processing = build_dataset_processing(db, store)
    asked = await processing.claim(second.id) or []
    assert [(f.path, f.needs_series) for f in asked] == [("b.csv", True)]  # a.csv has its series already
    done = await processing.complete(
        second.id, [FileRead(asked[0].id, asked[0].size_bytes, "b" * 64, 1, [], series=SeriesFound(["v"]))]
    )
    assert done.status == "ready"
    rows = (await db.execute(select(DatasetSeries.version_id, DatasetSeries.key).order_by(DatasetSeries.key))).all()
    assert sorted((str(v) == str(second.id), k) for v, k in rows) == [(False, "a"), (True, "a"), (True, "b")]


async def test_a_series_that_the_worker_did_not_describe_fails_the_version(db: AsyncSession) -> None:
    store = MemoryStore()
    version = await send(db, store, "timeseries", ("a.csv", CSV))
    processing = build_dataset_processing(db, store)
    (file,) = await processing.claim(version.id) or []
    assert file.needs_series
    done = await processing.complete(version.id, [FileRead(file.id, file.size_bytes, "a" * 64, 3, [])])
    assert done.status == "failed" and "series" in (done.error or "")


async def test_a_long_series_gets_a_summary_and_a_short_one_does_not(db: AsyncSession) -> None:
    store = MemoryStore()
    version = await send(db, store, "timeseries", ("a.csv", CSV))
    reader = Reader(db, store)
    await reader.process(version.id)
    assert await derivatives(db) == []  # three points need none
    wanted = build_dataset_derivatives(db, store)
    wanted._summary_min_points = 3  # noqa: SLF001
    files = await files_of(db, version)
    assert {
        kind: [path for _, path, _ in items] for kind, items in wanted.wanted_media(files, series=True).items()
    } == {"summary": ["a.csv"]}
    assert wanted.wanted_media(files, series=False) == {}  # not a dataset of series


async def test_an_error_is_the_files_fault(db: AsyncSession) -> None:
    assert issubclass(UnreadableDataFile, Exception) and MediaFound(1.0).duration_s == 1.0
    pytest.importorskip("pyarrow")
