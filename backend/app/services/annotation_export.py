import asyncio
import io
import re
import uuid
import zipfile
from dataclasses import dataclass

from app.models import Annotation
from app.repositories.annotations import AnnotationRepository
from app.services import image_exports
from app.services.actor import Actor
from app.services.annotations import IMAGES, AnnotationService, fingerprint
from app.services.dataset_access import EDITORS
from app.services.errors import InvalidTask, NotAllowed
from app.services.image_exports import FORMATS, PIXELS, Landmark, Shape, Shot
from app.services.image_files import ImageFiles

CONTENT_TYPES = {
    "coco": ("json", "application/json"),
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

    def __init__(self, tasks: AnnotationService, annotations: AnnotationRepository, images: ImageFiles) -> None:
        self._tasks = tasks
        self._annotations = annotations
        self._images = images

    @staticmethod
    def formats(task_type: str) -> tuple[str, ...]:
        return FORMATS.get(task_type, ())

    async def export(
        self, actor: Actor, task_id: uuid.UUID, fmt: str | None = None, annotator: str | None = None
    ) -> Export:
        task, dataset, role = await self._tasks.load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        if task.type not in IMAGES:
            raise InvalidTask("Only the tasks on images can be exported for now")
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

    @staticmethod
    def _one_per_image(answers: list[Annotation], annotator: str | None) -> list[Annotation]:
        """One answer for each image: the first given (they come oldest first), or the one of the annotator asked."""
        picked: dict[tuple[str, int], Annotation] = {}
        for a in answers:
            if annotator is not None and a.annotator_username != annotator:
                continue
            picked.setdefault((a.split, a.row_index), a)
        return list(picked.values())
