import uuid

from sqlalchemy import String, case, cast, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import (
    Annotation,
    AnnotationCaption,
    AnnotationCell,
    AnnotationChoice,
    AnnotationLabel,
    AnnotationRegion,
    AnnotationRegionLabel,
    AnnotationSpan,
    AnnotationTask,
    AnnotationTrack,
    ColumnAnnotation,
    Dataset,
    ImageKeypoint,
    ImageObject,
    QaPair,
    QaSource,
    TrackKeyframe,
)
from app.repositories.base import Repository
from app.repositories.datasets import _like_pattern, visible_to


class AnnotationRepository(Repository):
    # ---- tasks

    def add_task(self, task: AnnotationTask) -> None:
        self._db.add(task)

    async def task(self, task_id: uuid.UUID) -> AnnotationTask | None:
        return await self._db.get(AnnotationTask, task_id)

    async def tasks_of(self, dataset_id: uuid.UUID) -> list[AnnotationTask]:
        result = await self._db.execute(
            select(AnnotationTask)
            .where(AnnotationTask.dataset_id == dataset_id)
            .order_by(AnnotationTask.created_at, AnnotationTask.id)
        )
        return list(result.scalars())

    async def page_tasks(
        self,
        *,
        user_id: str,
        is_admin: bool,
        columnar: tuple[str, ...],
        query: str | None,
        task_type: str | None,
        dataset: tuple[str, str] | None,
        created_by_me: bool,
        status: str | None,
        sort: str,
        limit: int | None,
        offset: int,
    ) -> tuple[list[tuple[AnnotationTask, Dataset]], int]:
        """The tasks of the datasets the person may see, with their dataset: a page of them, and how many there are.

        `status` is what can be told without counting rows: `closed`, `todo` (open, nothing of mine submitted) or
        `started` (open, something of mine submitted: the ones to measure against their rows). `sort` is `updated`
        (the latest changed first) or `progress` (the fewest rows I submitted first). `limit=None` gives them all."""
        mine_rows = (
            select(func.count())
            .where(
                Annotation.task_id == AnnotationTask.id,
                Annotation.annotator == user_id,
                Annotation.status == "submitted",
            )
            .scalar_subquery()
        )
        mine_columns = (
            select(func.count())
            .where(ColumnAnnotation.task_id == AnnotationTask.id, ColumnAnnotation.annotator == user_id)
            .scalar_subquery()
        )
        submitted = case((AnnotationTask.type.in_(columnar), mine_columns), else_=mine_rows)
        conditions = [visible_to(user_id, is_admin)]
        if task_type:
            conditions.append(AnnotationTask.type == task_type)
        if dataset:
            conditions.append(Dataset.owner == dataset[0])
            conditions.append(Dataset.name == dataset[1])
        if created_by_me:
            conditions.append(AnnotationTask.created_by == user_id)
        if status == "closed":
            conditions.append(AnnotationTask.status == "closed")
        elif status in ("todo", "started"):
            conditions.append(AnnotationTask.status != "closed")
            conditions.append(submitted == 0 if status == "todo" else submitted > 0)
        if query:
            pattern = _like_pattern(query.strip())
            address = Dataset.owner + "/" + Dataset.name
            conditions.append(
                or_(*(cast(c, String).ilike(pattern, escape="\\") for c in (AnnotationTask.name, address)))
            )
        order = (
            (submitted.asc(), AnnotationTask.updated_at.desc(), AnnotationTask.id.desc())
            if sort == "progress"
            else (AnnotationTask.updated_at.desc(), AnnotationTask.id.desc())
        )
        found = (
            select(AnnotationTask, Dataset).join(Dataset, Dataset.id == AnnotationTask.dataset_id).where(*conditions)
        )
        found = found.order_by(*order).offset(offset)
        if limit is not None:
            found = found.limit(limit)
        rows = await self._db.execute(found)
        total = await self._db.execute(
            select(func.count())
            .select_from(AnnotationTask)
            .join(Dataset, Dataset.id == AnnotationTask.dataset_id)
            .where(*conditions)
        )
        return [(task, dataset_row) for task, dataset_row in rows.all()], total.scalar_one()

    async def name_taken(self, dataset_id: uuid.UUID, name: str, *, except_id: uuid.UUID | None = None) -> bool:
        query = (
            select(func.count())
            .select_from(AnnotationTask)
            .where(AnnotationTask.dataset_id == dataset_id, AnnotationTask.name == name)
        )
        if except_id is not None:
            query = query.where(AnnotationTask.id != except_id)
        return (await self._db.execute(query)).scalar_one() > 0

    async def delete_task(self, task: AnnotationTask) -> None:
        # The answers and the column notes go first: what they hold points to the labels, which go with the task.
        await self._db.execute(delete(Annotation).where(Annotation.task_id == task.id))
        await self._db.execute(delete(ColumnAnnotation).where(ColumnAnnotation.task_id == task.id))
        await self._db.delete(task)

    # ---- labels

    def add_label(self, label: AnnotationLabel) -> None:
        self._db.add(label)

    async def labels(self, task_id: uuid.UUID, *, with_deleted: bool = False) -> list[AnnotationLabel]:
        query = select(AnnotationLabel).where(AnnotationLabel.task_id == task_id)
        if not with_deleted:
            query = query.where(AnnotationLabel.deleted_at.is_(None))
        result = await self._db.execute(query.order_by(AnnotationLabel.position, AnnotationLabel.id))
        return list(result.scalars())

    async def usage(self, task_id: uuid.UUID) -> dict[uuid.UUID, int]:
        """How many answers use each label of a task: a label chosen (classification), or a label on a passage."""
        chosen = await self._db.execute(
            select(Annotation.label_id, func.count())
            .where(Annotation.task_id == task_id, Annotation.label_id.is_not(None))
            .group_by(Annotation.label_id)
        )
        marked = await self._db.execute(
            select(AnnotationSpan.label_id, func.count(func.distinct(AnnotationSpan.annotation_id)))
            .join(Annotation, Annotation.id == AnnotationSpan.annotation_id)
            .where(Annotation.task_id == task_id)
            .group_by(AnnotationSpan.label_id)
        )
        flagged = await self._db.execute(
            select(AnnotationCell.issue_label_id, func.count(func.distinct(AnnotationCell.annotation_id)))
            .join(Annotation, Annotation.id == AnnotationCell.annotation_id)
            .where(Annotation.task_id == task_id)
            .group_by(AnnotationCell.issue_label_id)
        )
        roles = await self._db.execute(
            select(ColumnAnnotation.role_label_id, func.count())
            .where(ColumnAnnotation.task_id == task_id, ColumnAnnotation.role_label_id.is_not(None))
            .group_by(ColumnAnnotation.role_label_id)
        )
        several = await self._db.execute(
            select(AnnotationChoice.label_id, func.count(func.distinct(AnnotationChoice.annotation_id)))
            .join(Annotation, Annotation.id == AnnotationChoice.annotation_id)
            .where(Annotation.task_id == task_id)
            .group_by(AnnotationChoice.label_id)
        )
        drawn = await self._db.execute(
            select(ImageObject.label_id, func.count(func.distinct(ImageObject.annotation_id)))
            .join(Annotation, Annotation.id == ImageObject.annotation_id)
            .where(Annotation.task_id == task_id)
            .group_by(ImageObject.label_id)
        )
        placed = await self._db.execute(
            select(ImageKeypoint.label_id, func.count(func.distinct(ImageKeypoint.annotation_id)))
            .join(Annotation, Annotation.id == ImageKeypoint.annotation_id)
            .where(Annotation.task_id == task_id)
            .group_by(ImageKeypoint.label_id)
        )
        marked_regions = await self._db.execute(
            select(AnnotationRegionLabel.label_id, func.count(func.distinct(AnnotationRegion.annotation_id)))
            .join(AnnotationRegion, AnnotationRegion.id == AnnotationRegionLabel.region_id)
            .join(Annotation, Annotation.id == AnnotationRegion.annotation_id)
            .where(Annotation.task_id == task_id)
            .group_by(AnnotationRegionLabel.label_id)
        )
        followed = await self._db.execute(
            select(AnnotationTrack.label_id, func.count(func.distinct(AnnotationTrack.annotation_id)))
            .join(Annotation, Annotation.id == AnnotationTrack.annotation_id)
            .where(Annotation.task_id == task_id)
            .group_by(AnnotationTrack.label_id)
        )
        usage: dict[uuid.UUID, int] = {}
        for label_id, count in [
            *followed.all(),
            *marked_regions.all(),
            *chosen.all(),
            *marked.all(),
            *flagged.all(),
            *roles.all(),
            *several.all(),
            *drawn.all(),
            *placed.all(),
        ]:
            if label_id is not None:
                usage[label_id] = usage.get(label_id, 0) + count
        return usage

    # ---- answers

    async def mine(self, task_id: uuid.UUID, annotator: str, split: str, row_index: int) -> Annotation | None:
        result = await self._db.execute(
            select(Annotation).where(
                Annotation.task_id == task_id,
                Annotation.annotator == annotator,
                Annotation.split == split,
                Annotation.row_index == row_index,
            )
        )
        return result.scalar_one_or_none()

    async def put(self, values: dict) -> Annotation:
        """My answer to a row: made, or replaced. The same call twice gives the same answer."""
        keys = ["task_id", "split", "row_index", "annotator"]
        changed = {k: v for k, v in values.items() if k not in keys}
        result = await self._db.execute(
            pg_insert(Annotation)
            .values(**values)
            .on_conflict_do_update(constraint="uq_annotations_row", set_=changed)
            .returning(Annotation)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one()

    async def remove(self, task_id: uuid.UUID, annotator: str, split: str, row_index: int) -> bool:
        removed = await self._db.execute(
            delete(Annotation)
            .where(
                Annotation.task_id == task_id,
                Annotation.annotator == annotator,
                Annotation.split == split,
                Annotation.row_index == row_index,
            )
            .returning(Annotation.id)
        )
        return removed.first() is not None

    async def mine_in(
        self, task_id: uuid.UUID, annotator: str, split: str, start: int, stop: int
    ) -> dict[int, Annotation]:
        """My answers to the rows [start, stop) of a split, by row."""
        result = await self._db.execute(
            select(Annotation).where(
                Annotation.task_id == task_id,
                Annotation.annotator == annotator,
                Annotation.split == split,
                Annotation.row_index >= start,
                Annotation.row_index < stop,
            )
        )
        return {a.row_index: a for a in result.scalars()}

    async def mine_at(
        self, task_id: uuid.UUID, annotator: str, split: str, indices: list[int]
    ) -> dict[int, Annotation]:
        """My answers to some rows of a split, by row."""
        if not indices:
            return {}
        result = await self._db.execute(
            select(Annotation).where(
                Annotation.task_id == task_id,
                Annotation.annotator == annotator,
                Annotation.split == split,
                Annotation.row_index.in_(indices),
            )
        )
        return {a.row_index: a for a in result.scalars()}

    async def submitted_of(self, task_id: uuid.UUID) -> list[Annotation]:
        """Every answer given for good (not a draft) to a task, the oldest first: what an export is made from."""
        result = await self._db.execute(
            select(Annotation)
            .where(Annotation.task_id == task_id, Annotation.status == "submitted")
            .order_by(Annotation.created_at, Annotation.id)
        )
        return list(result.scalars())

    async def submitted_rows(self, task_id: uuid.UUID, annotator: str, split: str) -> list[int]:
        """The rows of a split I have answered for good (not as a draft), in order."""
        result = await self._db.execute(
            select(Annotation.row_index)
            .where(
                Annotation.task_id == task_id,
                Annotation.annotator == annotator,
                Annotation.split == split,
                Annotation.status == "submitted",
            )
            .order_by(Annotation.row_index)
        )
        return list(result.scalars())

    async def counts(self, task_id: uuid.UUID, annotator: str) -> tuple[int, int, int, int]:
        """My answers, those of them that are submitted, the rows that have at least one answer, and how many people
        answered."""
        mine = await self._db.execute(
            select(func.count(), func.count().filter(Annotation.status == "submitted")).where(
                Annotation.task_id == task_id, Annotation.annotator == annotator
            )
        )
        rows = await self._db.execute(
            select(func.count()).select_from(
                select(Annotation.split, Annotation.row_index)
                .where(Annotation.task_id == task_id)
                .distinct()
                .subquery()
            )
        )
        people = await self._db.execute(
            select(func.count(func.distinct(Annotation.annotator))).where(Annotation.task_id == task_id)
        )
        done, submitted = mine.one()
        return done, submitted, rows.scalar_one(), people.scalar_one()

    # ---- what an answer holds besides a label: passages (extraction) and pairs of question and answer

    async def replace_content(
        self, annotation_id: uuid.UUID, spans: list[AnnotationSpan], pairs: list[tuple[QaPair, list[QaSource]]]
    ) -> None:
        """What my answer holds is replaced as a whole: the passages and the pairs it had are gone."""
        await self._db.execute(delete(AnnotationSpan).where(AnnotationSpan.annotation_id == annotation_id))
        await self._db.execute(delete(QaPair).where(QaPair.annotation_id == annotation_id))
        for span in spans:
            span.annotation_id = annotation_id
            self._db.add(span)
        for pair, sources in pairs:
            pair.annotation_id = annotation_id
            self._db.add(pair)
            await self._db.flush()
            for source in sources:
                source.pair_id = pair.id
                self._db.add(source)
        await self._db.flush()

    async def replace_image_content(
        self, annotation_id: uuid.UUID, choices: list[AnnotationChoice], captions: list[AnnotationCaption]
    ) -> None:
        """What the answer to an image holds besides a single label: several labels, several descriptions."""
        await self._db.execute(delete(AnnotationChoice).where(AnnotationChoice.annotation_id == annotation_id))
        await self._db.execute(delete(AnnotationCaption).where(AnnotationCaption.annotation_id == annotation_id))
        for item in (*choices, *captions):
            item.annotation_id = annotation_id
            self._db.add(item)
        await self._db.flush()

    async def replace_shapes(
        self, annotation_id: uuid.UUID, objects: list[ImageObject], keypoints: list[ImageKeypoint]
    ) -> None:
        """The shapes and the points of my answer to an image, replaced as a whole."""
        await self._db.execute(delete(ImageObject).where(ImageObject.annotation_id == annotation_id))
        await self._db.execute(delete(ImageKeypoint).where(ImageKeypoint.annotation_id == annotation_id))
        for item in (*objects, *keypoints):
            item.annotation_id = annotation_id
            self._db.add(item)
        await self._db.flush()

    async def replace_regions(
        self, annotation_id: uuid.UUID, regions: list[tuple[AnnotationRegion, list[uuid.UUID]]]
    ) -> None:
        """The regions of my answer on a sound, a video or a series, replaced as a whole."""
        await self._db.execute(delete(AnnotationRegion).where(AnnotationRegion.annotation_id == annotation_id))
        for region, label_ids in regions:
            region.annotation_id = annotation_id
            self._db.add(region)
            await self._db.flush()
            for label_id in label_ids:
                self._db.add(AnnotationRegionLabel(region_id=region.id, label_id=label_id))
        await self._db.flush()

    async def replace_object_tracks(
        self, annotation_id: uuid.UUID, tracks: list[tuple[AnnotationTrack, list[TrackKeyframe]]]
    ) -> None:
        """The objects followed in my answer on a video, replaced as a whole."""
        await self._db.execute(delete(AnnotationTrack).where(AnnotationTrack.annotation_id == annotation_id))
        for track, keyframes in tracks:
            track.annotation_id = annotation_id
            self._db.add(track)
            await self._db.flush()
            for keyframe in keyframes:
                keyframe.track_id = track.id
                self._db.add(keyframe)
        await self._db.flush()

    async def object_tracks_of(
        self, annotation_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[tuple[AnnotationTrack, list[TrackKeyframe]]]]:
        found: dict[uuid.UUID, list[tuple[AnnotationTrack, list[TrackKeyframe]]]] = {}
        if not annotation_ids:
            return found
        result = await self._db.execute(
            select(AnnotationTrack)
            .where(AnnotationTrack.annotation_id.in_(annotation_ids))
            .order_by(AnnotationTrack.position)
        )
        tracks = list(result.scalars())
        frames: dict[uuid.UUID, list[TrackKeyframe]] = {}
        if tracks:
            rows = await self._db.execute(
                select(TrackKeyframe)
                .where(TrackKeyframe.track_id.in_([t.id for t in tracks]))
                .order_by(TrackKeyframe.t)
            )
            for frame in rows.scalars():
                frames.setdefault(frame.track_id, []).append(frame)
        for track in tracks:
            found.setdefault(track.annotation_id, []).append((track, frames.get(track.id, [])))
        return found

    async def regions_of(
        self, annotation_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[tuple[AnnotationRegion, list[uuid.UUID]]]]:
        found: dict[uuid.UUID, list[tuple[AnnotationRegion, list[uuid.UUID]]]] = {}
        if not annotation_ids:
            return found
        result = await self._db.execute(
            select(AnnotationRegion)
            .where(AnnotationRegion.annotation_id.in_(annotation_ids))
            .order_by(AnnotationRegion.position)
        )
        regions = list(result.scalars())
        labels: dict[uuid.UUID, list[uuid.UUID]] = {}
        if regions:
            rows = await self._db.execute(
                select(AnnotationRegionLabel.region_id, AnnotationRegionLabel.label_id)
                .join(AnnotationLabel, AnnotationLabel.id == AnnotationRegionLabel.label_id)
                .where(AnnotationRegionLabel.region_id.in_([r.id for r in regions]))
                .order_by(AnnotationLabel.position)
            )
            for region_id, label_id in rows.all():
                labels.setdefault(region_id, []).append(label_id)
        for region in regions:
            found.setdefault(region.annotation_id, []).append((region, labels.get(region.id, [])))
        return found

    async def move_regions_to_first_track(self, task_id: uuid.UUID, tracks: int) -> None:
        """When tracks are removed, their regions are not: they go to the first track."""
        ids = select(Annotation.id).where(Annotation.task_id == task_id)
        await self._db.execute(
            update(AnnotationRegion)
            .where(AnnotationRegion.annotation_id.in_(ids), AnnotationRegion.track >= tracks)
            .values(track=0)
        )

    async def objects_of(self, annotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ImageObject]]:
        found: dict[uuid.UUID, list[ImageObject]] = {}
        if annotation_ids:
            result = await self._db.execute(
                select(ImageObject).where(ImageObject.annotation_id.in_(annotation_ids)).order_by(ImageObject.position)
            )
            for item in result.scalars():
                found.setdefault(item.annotation_id, []).append(item)
        return found

    async def keypoints_of(self, annotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ImageKeypoint]]:
        found: dict[uuid.UUID, list[ImageKeypoint]] = {}
        if annotation_ids:
            result = await self._db.execute(
                select(ImageKeypoint)
                .join(AnnotationLabel, AnnotationLabel.id == ImageKeypoint.label_id)
                .where(ImageKeypoint.annotation_id.in_(annotation_ids))
                .order_by(ImageKeypoint.instance, AnnotationLabel.position)
            )
            for item in result.scalars():
                found.setdefault(item.annotation_id, []).append(item)
        return found

    async def choices_of(self, annotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[AnnotationChoice]]:
        found: dict[uuid.UUID, list[AnnotationChoice]] = {}
        if annotation_ids:
            result = await self._db.execute(
                select(AnnotationChoice)
                .where(AnnotationChoice.annotation_id.in_(annotation_ids))
                .order_by(AnnotationChoice.position)
            )
            for choice in result.scalars():
                found.setdefault(choice.annotation_id, []).append(choice)
        return found

    async def captions_of(self, annotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[AnnotationCaption]]:
        found: dict[uuid.UUID, list[AnnotationCaption]] = {}
        if annotation_ids:
            result = await self._db.execute(
                select(AnnotationCaption)
                .where(AnnotationCaption.annotation_id.in_(annotation_ids))
                .order_by(AnnotationCaption.position)
            )
            for caption in result.scalars():
                found.setdefault(caption.annotation_id, []).append(caption)
        return found

    async def spans_of(self, annotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[AnnotationSpan]]:
        found: dict[uuid.UUID, list[AnnotationSpan]] = {}
        if not annotation_ids:
            return found
        result = await self._db.execute(
            select(AnnotationSpan)
            .where(AnnotationSpan.annotation_id.in_(annotation_ids))
            .order_by(AnnotationSpan.start_char, AnnotationSpan.end_char, AnnotationSpan.id)
        )
        for span in result.scalars():
            found.setdefault(span.annotation_id, []).append(span)
        return found

    async def pairs_of(self, annotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[tuple[QaPair, list[QaSource]]]]:
        found: dict[uuid.UUID, list[tuple[QaPair, list[QaSource]]]] = {}
        if not annotation_ids:
            return found
        pairs = (
            (
                await self._db.execute(
                    select(QaPair).where(QaPair.annotation_id.in_(annotation_ids)).order_by(QaPair.position, QaPair.id)
                )
            )
            .scalars()
            .all()
        )
        sources: dict[uuid.UUID, list[QaSource]] = {}
        if pairs:
            result = await self._db.execute(
                select(QaSource)
                .where(QaSource.pair_id.in_([p.id for p in pairs]))
                .order_by(QaSource.start_char, QaSource.end_char, QaSource.id)
            )
            for source in result.scalars():
                sources.setdefault(source.pair_id, []).append(source)
        for pair in pairs:
            found.setdefault(pair.annotation_id, []).append((pair, sources.get(pair.id, [])))
        return found

    # ---- the cells a person flagged in a row of a table

    async def cells_of(self, annotation_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[AnnotationCell]]:
        if not annotation_ids:
            return {}
        result = await self._db.execute(
            select(AnnotationCell)
            .where(AnnotationCell.annotation_id.in_(annotation_ids))
            .order_by(AnnotationCell.column_position)
        )
        found: dict[uuid.UUID, list[AnnotationCell]] = {}
        for cell in result.scalars():
            found.setdefault(cell.annotation_id, []).append(cell)
        return found

    async def replace_cells(self, annotation_id: uuid.UUID, cells: list[AnnotationCell]) -> None:
        """The cells flagged in a row are replaced as a whole, like the rest of an answer."""
        await self._db.execute(delete(AnnotationCell).where(AnnotationCell.annotation_id == annotation_id))
        for cell in cells:
            cell.annotation_id = annotation_id
            self._db.add(cell)

    # ---- the columns an annotator described

    async def column_annotations(self, task_id: uuid.UUID, *, annotator: str | None = None) -> list[ColumnAnnotation]:
        query = select(ColumnAnnotation).where(ColumnAnnotation.task_id == task_id)
        if annotator is not None:
            query = query.where(ColumnAnnotation.annotator == annotator)
        result = await self._db.execute(query.order_by(ColumnAnnotation.column_name, ColumnAnnotation.created_at))
        return list(result.scalars())

    async def put_column(self, values: dict) -> ColumnAnnotation:
        """My description of a column: made, or replaced."""
        keys = ["task_id", "annotator", "column_name"]
        changed = {k: v for k, v in values.items() if k not in keys}
        result = await self._db.execute(
            pg_insert(ColumnAnnotation)
            .values(**values)
            .on_conflict_do_update(constraint="uq_column_annotations_column", set_=changed)
            .returning(ColumnAnnotation)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one()

    async def remove_column(self, task_id: uuid.UUID, annotator: str, column_name: str) -> bool:
        removed = await self._db.execute(
            delete(ColumnAnnotation)
            .where(
                ColumnAnnotation.task_id == task_id,
                ColumnAnnotation.annotator == annotator,
                ColumnAnnotation.column_name == column_name,
            )
            .returning(ColumnAnnotation.id)
        )
        return removed.first() is not None

    async def column_counts(self, task_id: uuid.UUID, annotator: str) -> tuple[int, int, int]:
        """My descriptions, the columns that have at least one, and how many people described columns."""
        mine = await self._db.execute(
            select(func.count()).where(ColumnAnnotation.task_id == task_id, ColumnAnnotation.annotator == annotator)
        )
        columns = await self._db.execute(
            select(func.count(func.distinct(ColumnAnnotation.column_name))).where(ColumnAnnotation.task_id == task_id)
        )
        people = await self._db.execute(
            select(func.count(func.distinct(ColumnAnnotation.annotator))).where(ColumnAnnotation.task_id == task_id)
        )
        return mine.scalar_one(), columns.scalar_one(), people.scalar_one()
