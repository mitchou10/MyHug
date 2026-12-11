import asyncio
import io
import re
import uuid
import zipfile
from collections.abc import Hashable
from dataclasses import dataclass

from app.models import Annotation, AnnotationTask, Dataset
from app.repositories.annotations import AnnotationRepository
from app.services import (
    agreement,
    image_exports,
    preference_exports,
    rating_exports,
    text_exports,
    timed_exports,
    tracking_exports,
)
from app.services.actor import Actor
from app.services.annotation_agreement import AnnotationAgreementService
from app.services.annotations import (
    IMAGES,
    PREFERENCE,
    RATING,
    REGIONAL,
    TEXT_TO_TEXT,
    TRACKING,
    AnnotationService,
    fingerprint,
    preference_text,
)
from app.services.dataset_access import EDITORS
from app.services.errors import InvalidTask, NotAllowed
from app.services.image_exports import FORMATS, PIXELS, Landmark, Shape, Shot
from app.services.image_files import ImageFiles
from app.services.timed_files import TimedFiles
from app.services.tracking import Keyframe

CONTENT_TYPES = {
    "coco": ("json", "application/json"),
    "csv": ("csv", "text/csv"),
    "json": ("json", "application/json"),
    "rttm": ("rttm", "text/plain"),
    "mot": ("txt", "text/plain"),
    "geojson": ("geojson", "application/geo+json"),
    "jsonl": ("jsonl", "application/x-ndjson"),
    "parquet": ("parquet", "application/vnd.apache.parquet"),
}


@dataclass(frozen=True)
class Export:
    filename: str
    content_type: str
    data: bytes


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") or "task"


class AnnotationExportService:
    """What the annotators said about the images of a dataset, in the files other tools read. The server makes it all
    from the answers it holds: one answer for each image (the first one given, or the one of the annotator asked),
    and only the answers that were submitted, to the image as it is now. The people who can edit the dataset export."""

    def __init__(
        self,
        tasks: AnnotationService,
        annotations: AnnotationRepository,
        images: ImageFiles,
        timed: TimedFiles,
        agreement: AnnotationAgreementService,
    ) -> None:
        self._tasks = tasks
        self._annotations = annotations
        self._images = images
        self._timed = timed
        self._agreement = agreement

    @staticmethod
    def formats(task_type: str) -> tuple[str, ...]:
        return (
            FORMATS.get(task_type)
            or timed_exports.FORMATS.get(task_type)
            or rating_exports.FORMATS.get(task_type)
            or text_exports.FORMATS.get(task_type)
            or preference_exports.FORMATS.get(task_type)
            or tracking_exports.FORMATS.get(task_type, ())
        )

    async def export(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        fmt: str | None = None,
        annotator: str | None = None,
        *,
        consensus: bool = False,
        threshold: float = agreement.DEFAULT_THRESHOLD,
    ) -> Export:
        task, dataset, role = await self._tasks.load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        if consensus and (task.type not in REGIONAL or annotator is not None):
            raise InvalidTask("The consensus is for the stretches of a sound, a video or a series, and of everybody")
        if task.type in RATING:
            return await self._ratings(task, dataset, fmt, annotator)
        if task.type == TEXT_TO_TEXT:
            return await self._texts(actor, task, dataset, fmt, annotator)
        if task.type == PREFERENCE:
            return await self._preferences(actor, task, dataset, fmt, annotator)
        if task.type in REGIONAL:
            return await self._regions(task, dataset, fmt, annotator, consensus, threshold)
        if task.type in TRACKING:
            return await self._tracking(task, dataset, fmt, annotator)
        if task.type not in IMAGES:
            raise InvalidTask("Only the tasks on images, sounds, videos and series can be exported for now")
        allowed = self.formats(task.type)
        fmt = fmt or allowed[0]
        if fmt not in allowed:
            raise InvalidTask(f"This task is exported as {', '.join(allowed)}")
        version, found = await self._images.latest(dataset)
        chosen = self._one_per_image(await self._annotations.submitted_of(task.id), annotator)
        # An answer is kept when the image is still the one it was given on.
        kept: list[tuple[Annotation, str]] = []
        for a in chosen:
            files = found.get(a.split, [])
            if 0 <= a.row_index < len(files) and a.text_sha256 == fingerprint(
                files[a.row_index].sha256 or files[a.row_index].storage_key
            ):
                kept.append((a, files[a.row_index].path))
        ids = [a.id for a, _ in kept]
        objects = await self._annotations.objects_of(ids)
        points = await self._annotations.keypoints_of(ids)
        choices = await self._annotations.choices_of(ids)
        captions = await self._annotations.captions_of(ids)
        pairs = await self._annotations.pairs_of(ids)
        labels = await self._annotations.labels(task.id, with_deleted=True)
        used = {a.label_id for a, _ in kept if a.label_id} | {c.label_id for v in choices.values() for c in v}
        used |= {o.label_id for v in objects.values() for o in v} | {k.label_id for v in points.values() for k in v}
        names: dict[uuid.UUID, str] = {}
        for label in labels:
            if label.deleted_at is not None and label.id not in used:
                continue
            name = f"{label.name} (deleted)" if label.deleted_at is not None else label.name
            names[label.id] = name if name not in names.values() else f"{name} ({label.id.hex[:6]})"
        by_path = {f.path: f for files in found.values() for f in files}
        refs = await self._images.refs(dataset, version, [by_path[p] for _, p in kept]) if version and kept else []
        shots = [
            Shot(
                a.split,
                a.row_index,
                ref.path,
                ref.width,
                ref.height,
                labels=[names[a.label_id]] if a.label_id else [names[c.label_id] for c in choices.get(a.id, [])],
                captions=[c.text for c in captions.get(a.id, [])],
                pairs=[(p.question, p.answer) for p, _ in pairs.get(a.id, [])],
                shapes=[Shape(names[o.label_id], [(p[0], p[1]) for p in o.points]) for o in objects.get(a.id, [])],
                landmarks=[Landmark(k.instance, names[k.label_id], k.x, k.y, k.occluded) for k in points.get(a.id, [])],
            )
            for (a, _), ref in zip(kept, refs, strict=True)
        ]
        shots.sort(key=lambda s: (s.split, s.row_index))
        if fmt in PIXELS:
            unknown = [s.path for s in shots if s.width is None or s.height is None]
            if unknown:
                raise InvalidTask(f"The size of {unknown[0]} is not known: its pixels cannot be counted")
        files = await asyncio.to_thread(
            image_exports.build,
            task.type,
            fmt,
            task.name,
            list(names.values()),
            shots,
            multiple=bool(task.config.get("multiple")),
        )
        base = _slug(task.name)
        if len(files) == 1:
            ext, content_type = CONTENT_TYPES[fmt]
            return Export(f"{base}.{ext}", content_type, files[0][1])
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, data in files:
                archive.writestr(f"{base}/{path}", data)
        return Export(f"{base}-{fmt}.zip", "application/zip", out.getvalue())

    async def _ratings(self, task: AnnotationTask, dataset: Dataset, fmt: str | None, annotator: str | None) -> Export:
        """The numbers given to the images, sounds, videos and series: the answer of one annotator for each element
        (the first one given, or the one of `annotator`), for the element as it is now."""
        allowed = self.formats(task.type)
        fmt = fmt or allowed[0]
        if fmt not in allowed:
            raise InvalidTask(f"This task is exported as {', '.join(allowed)}")
        kind = task.type.split("_")[0]
        elements: dict[str, list[tuple[str, str]]] = {}  # split -> (what to call the element, what an answer saw of it)
        if kind == "image":
            _, files = await self._images.latest(dataset)
            for split, items in files.items():
                elements[split] = [(f.path, f.sha256 or f.storage_key) for f in items]
        else:
            _, found = await self._timed.latest(dataset, kind)
            for split, items in found.items():
                elements[split] = [
                    (e.series.key if e.series is not None else e.file.path, e.fingerprint) for e in items
                ]
        ratings = []
        for a in sorted(
            self._one_per_image(await self._annotations.submitted_of(task.id), annotator),
            key=lambda x: (x.split, x.row_index),
        ):
            known = elements.get(a.split, [])
            if (
                a.value is None
                or not 0 <= a.row_index < len(known)
                or a.text_sha256 != fingerprint(known[a.row_index][1])
            ):
                continue
            ratings.append(
                rating_exports.Rating(
                    a.split, a.row_index, known[a.row_index][0], float(a.value), a.annotator_username, a.reason
                )
            )
        ext, content_type = CONTENT_TYPES[fmt]
        return Export(f"{_slug(task.name)}.{ext}", content_type, rating_exports.build(fmt, ratings))

    async def _texts(
        self, actor: Actor, task: AnnotationTask, dataset: Dataset, fmt: str | None, annotator: str | None
    ) -> Export:
        """The texts written for the rows: the answer of one annotator for each row (the first one given, or the one of
        `annotator`), for the row as it is now (an answer given to a source that changed is left out)."""
        allowed = self.formats(task.type)
        fmt = fmt or allowed[0]
        if fmt not in allowed:
            raise InvalidTask(f"This task is exported as {', '.join(allowed)}")
        chosen = sorted(
            self._one_per_image(await self._annotations.submitted_of(task.id), annotator),
            key=lambda x: (x.split, x.row_index),
        )
        captions = await self._annotations.captions_of([a.id for a in chosen])
        page = 100
        wanted = task.config.get("reference_column")
        # The rows of each window of a split, read once: the cells, the place of the source and of the reference.
        windows: dict[tuple[str, int], tuple[list[list[object]], int | None, int | None]] = {}
        written: list[text_exports.Written] = []
        for a in chosen:
            texts = [c.text for c in captions.get(a.id, [])]
            key = (a.split, a.row_index // page)
            if not texts:
                continue
            if key not in windows:
                names, rows, column = await self._tasks.window(actor, task, dataset, a.split, key[1] * page, page)
                windows[key] = (rows, column, names.index(wanted) if wanted in names else None)
            rows, column, reference = windows[key]
            at = a.row_index - key[1] * page
            if at >= len(rows) or column is None:
                continue
            source = str(rows[at][column] or "")
            if a.text_sha256 != fingerprint(source):
                continue
            written.append(
                text_exports.Written(
                    a.split,
                    a.row_index,
                    source,
                    str(rows[at][reference] or "") if wanted is not None and reference is not None else None,
                    texts,
                    a.annotator_username,
                    a.reason,
                )
            )
        ext, content_type = CONTENT_TYPES[fmt]
        return Export(f"{_slug(task.name)}.{ext}", content_type, text_exports.build(fmt, written))

    async def _preferences(
        self, actor: Actor, task: AnnotationTask, dataset: Dataset, fmt: str | None, annotator: str | None
    ) -> Export:
        """Which output was better, for each row: the answer of one annotator (the first one given, or the one of
        `annotator`), for the prompt and the outputs as they are now (an answer given to outputs that changed is left
        out)."""
        allowed = self.formats(task.type)
        fmt = fmt or allowed[0]
        if fmt not in allowed:
            raise InvalidTask(f"This task is exported as {', '.join(allowed)}")
        chosen = sorted(
            self._one_per_image(await self._annotations.submitted_of(task.id), annotator),
            key=lambda x: (x.split, x.row_index),
        )
        names_of = {label.id: label.name for label in await self._annotations.labels(task.id, with_deleted=True)}
        page = 100
        windows: dict[tuple[str, int], tuple[list[list[object]], tuple[int | None, int, int]]] = {}
        judged: list[preference_exports.Judged] = []
        for a in chosen:
            better = names_of.get(a.label_id) if a.label_id else None
            if better is None:
                continue
            key = (a.split, a.row_index // page)
            if key not in windows:
                names, rows, _ = await self._tasks.window(actor, task, dataset, a.split, key[1] * page, page)
                windows[key] = (rows, self._tasks.preference_columns(task, names))
            rows, (prompt, first, second) = windows[key]
            at = a.row_index - key[1] * page
            if at >= len(rows):
                continue
            cells = rows[at]
            said = (
                str(cells[prompt] or "") if prompt is not None else "",
                str(cells[first] or ""),
                str(cells[second] or ""),
            )
            if a.text_sha256 != fingerprint(preference_text(*said)):
                continue
            judged.append(
                preference_exports.Judged(
                    a.split,
                    a.row_index,
                    said[0],
                    said[1],
                    said[2],
                    better,
                    a.annotator_username,
                    list(a.criteria or []),
                    a.reason,
                )
            )
        ext, content_type = CONTENT_TYPES[fmt]
        return Export(f"{_slug(task.name)}.{ext}", content_type, preference_exports.build(fmt, judged))

    async def _regions(
        self,
        task: AnnotationTask,
        dataset: Dataset,
        fmt: str | None,
        annotator: str | None,
        consensus: bool,
        threshold: float,
    ) -> Export:
        """The stretches of the sounds, videos and series: the answer of one annotator for each element (the first one
        given, or the one of `annotator`), or with `consensus` the stretches that more than half of them marked."""
        allowed = self.formats(task.type)
        fmt = fmt or allowed[0]
        if fmt not in allowed:
            raise InvalidTask(f"This task is exported as {', '.join(allowed)}")
        kind = task.type.split("_")[0]
        _, found = await self._timed.latest(dataset, kind)

        def current(a: Annotation) -> bool:
            """The element is still the one the answer was given to."""
            elements = found.get(a.split, [])
            return 0 <= a.row_index < len(elements) and a.text_sha256 == fingerprint(elements[a.row_index].fingerprint)

        compared = agreement.TRANSCRIPTION if task.type == "audio_transcription" else agreement.REGIONS
        rows = await self._agreement.answers_of(task, compared, current)
        labels = await self._annotations.labels(task.id, with_deleted=True)
        order: dict[Hashable, int] = {label.id: i for i, label in enumerate(labels)}
        names: dict[Hashable, str] = {
            label.id: f"{label.name} (deleted)" if label.deleted_at is not None else label.name for label in labels
        }
        tracks = list(task.config.get("tracks") or ["Track 1"])

        def segment(item: agreement.Item | agreement.Merged) -> timed_exports.Segment:
            label = names.get(item.label) if item.label is not None else None
            track = tracks[item.track] if item.track < len(tracks) else f"Track {item.track + 1}"
            return timed_exports.Segment(item.start, item.end, label, track, item.text)

        clips = []
        for (split, row_index), given in sorted(rows.items()):
            element = found[split][row_index]
            if consensus:
                items: tuple = agreement.merge(compared, [g.answer for g in given], threshold, order)
            else:
                mine = [g for g in given if annotator is None or g.annotation.annotator_username == annotator]
                items = mine[0].answer.items if mine else ()
                if not mine:
                    continue
            name = element.series.key if element.series is not None else element.file.path
            clips.append(timed_exports.Clip(split, row_index, name, [segment(i) for i in items]))
        files = timed_exports.build(task.type, fmt, clips)
        base = _slug(task.name)
        if len(files) == 1 and fmt not in timed_exports.PER_ELEMENT:
            ext, content_type = CONTENT_TYPES[fmt]
            return Export(f"{base}.{ext}", content_type, files[0][1])
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, data in files:
                archive.writestr(f"{base}/{path}", data)
        return Export(f"{base}-{fmt}.zip", "application/zip", out.getvalue())

    async def _tracking(self, task: AnnotationTask, dataset: Dataset, fmt: str | None, annotator: str | None) -> Export:
        """The objects followed in the videos: the answer of one annotator for each video (the first one given, or the
        one of `annotator`), for the video as it is now."""
        allowed = self.formats(task.type)
        fmt = fmt or allowed[0]
        if fmt not in allowed:
            raise InvalidTask(f"This task is exported as {', '.join(allowed)}")
        _, found = await self._timed.latest(dataset, "video")
        kept = [
            a
            for a in await self._annotations.submitted_of(task.id)
            if 0 <= a.row_index < len(found.get(a.split, []))
            and a.text_sha256 == fingerprint(found[a.split][a.row_index].fingerprint)
        ]
        chosen = sorted(self._one_per_image(kept, annotator), key=lambda a: (a.split, a.row_index))
        tracks = await self._annotations.object_tracks_of([a.id for a in chosen])
        labels = await self._annotations.labels(task.id, with_deleted=True)
        classes = {label.id: i for i, label in enumerate(labels, start=1)}
        names = {
            label.id: f"{label.name} (deleted)" if label.deleted_at is not None else label.name for label in labels
        }
        videos = []
        for a in chosen:
            file = found[a.split][a.row_index].file
            if fmt in tracking_exports.SAMPLED and not (file.fps and file.width and file.height):
                raise InvalidTask(
                    f"The frame rate or the size of {file.path} is not known: its images cannot be counted"
                )
            traces = [
                tracking_exports.Trace(
                    names[t.label_id],
                    classes[t.label_id],
                    [Keyframe(float(k.t), (k.x1, k.y1, k.x2, k.y2), k.outside) for k in frames],
                )
                for t, frames in tracks.get(a.id, [])
            ]
            videos.append(
                tracking_exports.Footage(
                    a.split, a.row_index, file.path, file.duration_s or 0.0, file.fps, file.width, file.height, traces
                )
            )
        files = tracking_exports.build(fmt, videos, [label.name for label in labels])
        base = _slug(task.name)
        if len(files) == 1:
            ext, content_type = CONTENT_TYPES[fmt]
            return Export(f"{base}.{ext}", content_type, files[0][1])
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, data in files:
                archive.writestr(f"{base}/{path}", data)
        return Export(f"{base}-{fmt}.zip", "application/zip", out.getvalue())

    @staticmethod
    def _one_per_image(answers: list[Annotation], annotator: str | None) -> list[Annotation]:
        """One answer for each image: the first given (they come oldest first), or the one of the annotator asked."""
        picked: dict[tuple[str, int], Annotation] = {}
        for a in answers:
            if annotator is not None and a.annotator_username != annotator:
                continue
            picked.setdefault((a.split, a.row_index), a)
        return list(picked.values())
