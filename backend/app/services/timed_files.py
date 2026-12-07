from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote

from app.models import Dataset, DatasetFile, DatasetSeries, DatasetVersion
from app.repositories.dataset_versions import DatasetVersionRepository
from app.services import tables
from app.services.dataset_versions import DatasetVersionService

AUDIO, VIDEO = "audio/", "video/"
ORDER = ("train", "validation", "test")


@dataclass(frozen=True)
class MediaRef:
    """A sound or a video as a row of a task: where to play it (the API answers with a signed address), what the system
    made of it to draw it (None while it is not ready), and what is known of it."""

    path: str
    url: str
    peaks_url: str | None
    proxy_url: str | None
    duration_s: float
    sample_rate: int | None
    channels: int | None
    fps: float | None
    width: int | None
    height: int | None


@dataclass(frozen=True)
class SeriesRef:
    """A series as a row of a task: what is known of it without reading its values."""

    id: str
    key: str
    points: int
    time_column: str | None
    start: datetime | None
    end: datetime | None
    freq: str | None
    value_columns: list[Any]


@dataclass(frozen=True)
class Element:
    """An element of a task: its file (for a series, the one it is read from) and the series, if it is one."""

    file: DatasetFile
    series: DatasetSeries | None = None

    @property
    def fingerprint(self) -> str:
        """What an answer saw of the element: the content of its file."""
        return self.file.sha256 or self.file.storage_key


def _sorted(found: dict[str, list[Element]]) -> dict[str, list[Element]]:
    return dict(sorted(found.items(), key=lambda kv: (ORDER.index(kv[0]) if kv[0] in ORDER else 3, kv[0])))


class TimedFiles:
    """The sounds, the videos and the series of a dataset as the rows of an annotation task: one row per element of the
    latest version, in the order of their path, in the split their path says (`train` when it says none). As with the
    images, the row of an element is its place in that list."""

    def __init__(self, versions: DatasetVersionRepository, files: DatasetVersionService) -> None:
        self._versions = versions
        self._files = files

    async def latest(self, dataset: Dataset, kind: str) -> tuple[DatasetVersion | None, dict[str, list[Element]]]:
        """`kind` is `audio`, `video` or `timeseries`. Only the sounds and videos that were looked into count."""
        version = await self._versions.latest(dataset.id)
        if version is None:
            return None, {}
        found: dict[str, list[Element]] = {}
        if kind == "timeseries":
            files = {f.id: f for f in await self._versions.files(version.id)}
            series = [s for s in (await self._versions.series_of(version.id)).values() if s.file_id in files]
            for item in sorted(series, key=lambda s: files[s.file_id].path):
                found.setdefault(tables.split_of(files[item.file_id].path), []).append(
                    Element(files[item.file_id], item)
                )
        else:
            prefix = AUDIO if kind == "audio" else VIDEO
            for file in sorted(await self._versions.files(version.id), key=lambda f: f.path):
                if file.content_type.startswith(prefix) and file.duration_s is not None:
                    found.setdefault(tables.split_of(file.path), []).append(Element(file))
        return version, _sorted(found)

    async def media(self, dataset: Dataset, version: DatasetVersion, elements: list[Element]) -> list[MediaRef]:
        files = [e.file for e in elements]
        ready = await self._files.prepared(files)
        base = f"/api/datasets/{quote(dataset.owner)}/{quote(dataset.name)}/files"
        refs = []
        for f in files:
            url = f"{base}/{quote(f.path)}?version={version.number}"
            sound, ok = f.content_type.startswith(AUDIO), ready.get(f.path, False)
            refs.append(
                MediaRef(
                    f.path,
                    f"{url}&format=stream",
                    f"{url}&format=peaks" if sound and ok else None,
                    f"{url}&format=proxy" if not sound and ok else None,
                    f.duration_s or 0.0,
                    f.sample_rate,
                    f.channels,
                    f.fps,
                    f.width,
                    f.height,
                )
            )
        return refs

    @staticmethod
    def series(elements: list[Element]) -> list[SeriesRef]:
        return [
            SeriesRef(str(s.id), s.key, s.points, s.time_column, s.start, s.end, s.freq, list(s.value_columns))
            for s in (e.series for e in elements)
            if s is not None
        ]
