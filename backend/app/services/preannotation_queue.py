"""Runs given to a preannotator. A person launches a run for a task and chooses who does it; the rows to do are chosen
once and kept. The preannotator comes to take them by batches (a **claim**), each under a lease that ends: what it does
not answer in time is given again, up to a number of tries. It sends its proposals back (the **results**), which are
checked like any other proposals. Nothing here runs a model."""

import random
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import settings
from app.models import AnnotationLabel, AnnotationTask, PreannotationItem, PreannotationRun, Preannotator
from app.models.preannotation import DONE, FAILED, QUEUED, RUNNING
from app.repositories.annotations import AnnotationRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.repositories.model_versions import ModelVersionRepository
from app.repositories.preannotations import PreannotationRepository
from app.services.actor import Actor
from app.services.annotations import COLUMNAR, IMAGES, REGIONAL, TABULAR, TRACKING, AnnotationService, ColumnSample
from app.services.dataset_access import EDITORS
from app.services.errors import (
    ExternalPreannotatorRefused,
    InvalidRun,
    LeaseNotFound,
    NotAllowed,
    PreannotatorLeft,
    PreannotatorOffline,
    RunInProgress,
    RunLimitReached,
    RunNotRunning,
    ServiceError,
)
from app.services.image_files import SignedImage
from app.services.model_access import ModelAccess
from app.services.preannotations import PROPOSABLE, PreannotationService, ProposalItem, RunView
from app.services.preannotators import PreannotatorService, is_online, resolve_params
from app.services.timed_files import SignedMedia, SignedSeries

MODES = ("unannotated", "all", "sample")
MAX_ERROR = 500
IMAGE_GRACE_SECONDS = 300
# The sounds and the videos a model can propose for.
MEDIA = (
    "audio_classification",
    "audio_caption",
    "video_classification",
    "video_caption",
    *TRACKING,
    "timeseries_classification",
    "timeseries_caption",
    "audio_rating",
    "video_rating",
    "timeseries_rating",
    *REGIONAL,
)


@dataclass(frozen=True)
class Selection:
    """Which rows a run does: the ones nobody answered yet (the default), all of them, or a sample of the first."""

    mode: str = "unannotated"
    size: int | None = None
    seed: int | None = None


@dataclass(frozen=True)
class ClaimedItem:
    split: str
    row_index: int
    # The text of the row (a task on text), or the columns and the cells of the row (a task on a table).
    text: str | None = None
    columns: list[str] | None = None
    values: list[Any] | None = None
    # A task on images: the image, as an address that opens it for a while.
    image: SignedImage | None = None
    # A task on a sound or a video: the file, as an address that opens it for a while, and what is known of it.
    media: SignedMedia | None = None
    # A task on a series: the file it is read from, as an address that opens it for a while, and what is known of it.
    series: SignedSeries | None = None
    # A task that describes the columns: the column and a few of its values (never the whole table).
    column: ColumnSample | None = None


@dataclass(frozen=True)
class Claim:
    """A batch for a preannotator: under which lease, until when, what the task is and how to run the model."""

    lease: uuid.UUID
    run_id: uuid.UUID
    expires_at: datetime
    task: AnnotationTask
    labels: list[AnnotationLabel]
    params: dict[str, Any]
    items: list[ClaimedItem]


@dataclass(frozen=True)
class Failure:
    split: str
    row_index: int
    message: str


@dataclass(frozen=True)
class Outcome:
    """What became of a batch of results: the proposals kept, the ones refused (by their place in the results) and the
    rows that failed."""

    kept: int
    skipped: int
    rejected: list[tuple[int, str]] = field(default_factory=list)
    failed: int = 0
    run_status: str = RUNNING


def _now() -> datetime:
    return datetime.now(UTC)


class PreannotationQueue:
    def __init__(
        self,
        annotations: AnnotationService,
        answers: AnnotationRepository,
        runs: PreannotationService,
        proposals: PreannotationRepository,
        preannotators: PreannotatorService,
        versions: DatasetVersionRepository,
        models: ModelAccess,
        model_versions: ModelVersionRepository,
    ) -> None:
        self._models = models
        self._model_versions = model_versions
        self._annotations = annotations
        self._answers = answers
        self._runs = runs
        self._proposals = proposals
        self._preannotators = preannotators
        self._versions = versions

    # ---- launching

    async def start(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        *,
        preannotator: str,
        params: dict[str, Any],
        selection: Selection,
        trained: tuple[str, int] | None = None,
    ) -> RunView:
        """Gives a task to a preannotator. Refused when it does not answer this kind of task, is not there, or is not
        for the person; when a run given to a preannotator is already going on for the task; or when there is nothing
        to do. The rows are chosen now and kept."""
        task, dataset, role = await self._annotations.load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        if task.type not in PROPOSABLE:
            raise InvalidRun("A preannotator cannot propose an answer for this kind of task yet")
        owner, _, name = preannotator.partition("/")
        found = await self._preannotators.usable(actor, owner, name)
        if task.type not in found.task_types:
            raise InvalidRun(f"This preannotator does not answer {task.type}: it answers {', '.join(found.task_types)}")
        if found.modalities and dataset.modality not in found.modalities:
            raise InvalidRun(f"This preannotator does not read {dataset.modality}")
        if found.left_at is not None or not is_online(found):
            raise PreannotatorOffline
        if found.owner != dataset.owner.lower() and not dataset.allow_external_preannotators:
            raise ExternalPreannotatorRefused
        since = _now() - timedelta(days=1)
        if await self._proposals.runs_given_since(task.id, since) >= settings.PREANNOTATION_MAX_RUNS_PER_DAY:
            raise RunLimitReached
        if await self._proposals.busy_run(task.id) is not None:
            raise RunInProgress
        resolved = resolve_params(found.params, params)
        model_name, version_name = found.name, found.version
        if trained is not None:
            # The proposals are told by the model that was trained and its version, not by the program that serves it.
            model_name, number = await self._trained(actor, trained)
            version_name = str(number)
            resolved = {**resolved, "_model": {"name": model_name, "version": number}}
        rows = await self._rows(task, dataset, selection)
        run = PreannotationRun(
            task_id=task.id,
            status=QUEUED,
            model=model_name,
            version=version_name,
            expected=len(rows),
            params=resolved,
            started_by=actor.user_id,
            started_by_username=actor.username,
            preannotator_id=found.id,
            selection={"mode": selection.mode, "size": selection.size, "seed": selection.seed, "total": len(rows)},
        )
        self._proposals.add_run(run)
        await self._proposals.flush()
        await self._proposals.add_items(run.id, rows)
        await self._proposals.commit()
        return (await self._runs.views_of([run], True))[0]

    async def _trained(self, actor: Actor, trained: tuple[str, int]) -> tuple[str, int]:
        """The model and the version, if the person can read them and the version is made."""
        address, number = trained
        owner, _, name = address.partition("/")
        model, _ = await self._models.get_readable(actor, owner, name)
        version = await self._model_versions.get(model.id, number)
        if version is None:
            raise InvalidRun("This model has no such version")
        return f"{model.owner}/{model.name}", number

    async def _rows(self, task: AnnotationTask, dataset: Any, selection: Selection) -> list[tuple[str, int]]:
        if selection.mode not in MODES:
            raise InvalidRun(f"The rows are chosen among {', '.join(MODES)}")
        if (selection.mode == "sample") != (selection.size is not None):
            raise InvalidRun("A sample has a size, and only a sample does")
        counts = await self._annotations.row_counts(task, dataset)
        if not counts:
            raise InvalidRun("The dataset has no rows yet")
        every = [(split, i) for split, rows in counts.items() for i in range(rows)]
        if selection.mode != "all":
            answered = await self._proposals.answered_rows(task.id)
            every = [row for row in every if row not in answered]
        if selection.mode == "sample":
            assert selection.size is not None
            if selection.size < 1:
                raise InvalidRun("A sample has at least one row")
            every = sorted(random.Random(selection.seed).sample(every, min(selection.size, len(every))))
        if not every:
            raise InvalidRun("There is no row to do")
        if len(every) > settings.PREANNOTATION_MAX_ITEMS:
            raise InvalidRun(
                f"A run has at most {settings.PREANNOTATION_MAX_ITEMS} rows: choose a sample of that size or less"
            )
        return every

    # ---- taking a batch

    async def claim(self, actor: Actor, owner: str, name: str, limit: int | None = None) -> Claim | None:
        """The next batch for a preannotator, from its oldest run that has rows left, or None when there is nothing to
        do. Asking is a sign of life."""
        found = await self._preannotators.own(actor, owner, name)
        if found.left_at is not None:
            raise PreannotatorLeft
        await self._preannotators.touch(found)
        size = min(limit or found.max_batch, found.max_batch, settings.PREANNOTATION_MAX_LEASE_ITEMS)
        for run in await self._proposals.runs_to_do(found.id):
            claim = await self._lease(run, size, found.owner)
            if claim is not None:
                await self._proposals.commit()
                return claim
            await self._finish_if_done(run)
        await self._proposals.commit()
        return None

    async def _lease(self, run: PreannotationRun, size: int, owner: str) -> Claim | None:
        launcher = Actor(user_id=run.started_by, username=run.started_by_username)
        try:
            task, dataset, role = await self._annotations.load(launcher, run.task_id)
            if role not in EDITORS:
                raise NotAllowed
        except ServiceError:
            run.status, run.error = FAILED, "The person who launched this run can no longer read the dataset"
            return None
        if owner != dataset.owner.lower() and not dataset.allow_external_preannotators:  # the owner changed its mind
            run.status, run.error = FAILED, "The owner of the dataset no longer lets this preannotator read its rows"
            return None
        now = _now()
        await self._proposals.give_up_leases(run.id, now, settings.PREANNOTATION_MAX_TRIES)
        lease, until = uuid.uuid4(), now + timedelta(seconds=settings.PREANNOTATION_LEASE_SECONDS)
        picked: list[PreannotationItem] = []
        for _ in range(5):  # rows answered by hand since the launch are left out; look further for others
            free = await self._proposals.free_items(run.id, now, size - len(picked))
            if not free:
                break
            if run.selection.get("mode") != "all":
                done = await self._proposals.answered(task.id, [(i.split, i.row_index) for i in free])
                skipped = [i for i in free if (i.split, i.row_index) in done]
                await self._proposals.finish_items([i.id for i in skipped], failed=False, error="Answered by hand")
                free = [i for i in free if (i.split, i.row_index) not in done]
            for item in free:  # taken at once, so that the next look does not give them again
                item.status, item.lease_token, item.lease_until, item.tries = "leased", lease, until, item.tries + 1
            picked.extend(free)
            if len(picked) >= size:
                break
        if not picked:
            return None
        if run.status == QUEUED:
            run.status = RUNNING
        items = await self._read(launcher, task, dataset, picked)
        await self._proposals.flush()
        if not items:
            return None
        return Claim(
            lease,
            run.id,
            until,
            task,
            await self._answers.labels(task.id),
            dict(run.params),
            items,
        )

    async def _read(
        self, launcher: Actor, task: AnnotationTask, dataset: Any, picked: list[PreannotationItem]
    ) -> list[ClaimedItem]:
        """The rows of the batch, read as the person who launched the run may read them: a run of consecutive rows is
        read in one go. A row that cannot be read failed."""
        if task.type in IMAGES:
            return await self._read_images(task, dataset, picked)
        if task.type in COLUMNAR:
            return await self._read_columns(launcher, dataset, picked)
        if task.type in MEDIA:
            return await self._read_media(task, dataset, picked)
        by_split: dict[str, list[PreannotationItem]] = {}
        for item in sorted(picked, key=lambda i: (i.split, i.row_index)):
            by_split.setdefault(item.split, []).append(item)
        out: list[ClaimedItem] = []
        for split, items in by_split.items():
            groups: list[list[PreannotationItem]] = []
            for item in items:
                if groups and groups[-1][-1].row_index + 1 == item.row_index:
                    groups[-1].append(item)
                else:
                    groups.append([item])
            for group in groups:
                try:
                    names, rows, column = await self._annotations.window(
                        launcher, task, dataset, split, group[0].row_index, len(group)
                    )
                except ServiceError as error:
                    await self._proposals.finish_items([i.id for i in group], failed=True, error=str(error)[:MAX_ERROR])
                    continue
                for item, row in zip(group, rows, strict=False):
                    if task.type in (*TABULAR, "preference"):
                        # A preference is given as the whole row: the task says which columns are the prompt and the outputs.
                        out.append(ClaimedItem(split, item.row_index, columns=names, values=list(row)))
                    else:
                        assert column is not None
                        out.append(ClaimedItem(split, item.row_index, text=str(row[column] or "")))
                missing = group[len(rows) :]
                await self._proposals.finish_items([i.id for i in missing], failed=True, error="The row is gone")
        return out

    async def _read_columns(self, launcher: Actor, dataset: Any, picked: list[PreannotationItem]) -> list[ClaimedItem]:
        """The columns of the batch, each with a few of its values, read as the person who launched the run may read
        them. A column that is no longer there failed."""
        try:
            found = await self._annotations.column_samples(launcher, dataset, [i.row_index for i in picked])
        except ServiceError as error:
            await self._proposals.finish_items([i.id for i in picked], failed=True, error=str(error)[:MAX_ERROR])
            return []
        names = await self._annotations.column_names(dataset)
        by_name = {c.name: c for c in found}
        out: list[ClaimedItem] = []
        for item in picked:
            place = item.row_index
            column = by_name.get(names[place]) if 0 <= place < len(names) else None
            if column is None:
                await self._proposals.finish_items([item.id], failed=True, error="The column is gone")
                continue
            out.append(ClaimedItem(item.split, item.row_index, column=column))
        return out

    async def _read_media(
        self, task: AnnotationTask, dataset: Any, picked: list[PreannotationItem]
    ) -> list[ClaimedItem]:
        """The sounds or the videos of the batch, each with an address that opens it until the lease ends (a little
        after). The preannotator reads them from the storage, not from the API."""
        expires_in = settings.PREANNOTATION_LEASE_SECONDS + IMAGE_GRACE_SECONDS
        out: list[ClaimedItem] = []
        by_split: dict[str, list[PreannotationItem]] = {}
        for item in sorted(picked, key=lambda i: (i.split, i.row_index)):
            by_split.setdefault(item.split, []).append(item)
        for split, items in by_split.items():
            first, last = items[0].row_index, items[-1].row_index
            sign = (
                self._annotations.signed_series
                if task.type.startswith("timeseries")
                else self._annotations.signed_media
            )
            found = await sign(task, dataset, split, first, last - first + 1, expires_in)
            for item in items:
                place = item.row_index - first
                if place >= len(found):
                    await self._proposals.finish_items([item.id], failed=True, error="The file is gone")
                    continue
                one = found[place]
                if isinstance(one, SignedSeries):
                    out.append(ClaimedItem(split, item.row_index, series=one))
                else:
                    out.append(ClaimedItem(split, item.row_index, media=one))
        return out

    async def _read_images(
        self, task: AnnotationTask, dataset: Any, picked: list[PreannotationItem]
    ) -> list[ClaimedItem]:
        """The images of the batch, each with an address that opens it until the lease ends (a little after, so that a
        batch sent at the last moment is read). The preannotator reads the images from the storage, not from the API."""
        expires_in = settings.PREANNOTATION_LEASE_SECONDS + IMAGE_GRACE_SECONDS
        out: list[ClaimedItem] = []
        by_split: dict[str, list[PreannotationItem]] = {}
        for item in sorted(picked, key=lambda i: (i.split, i.row_index)):
            by_split.setdefault(item.split, []).append(item)
        for split, items in by_split.items():
            first, last = items[0].row_index, items[-1].row_index
            images = await self._annotations.signed_images(task, dataset, split, first, last - first + 1, expires_in)
            for item in items:
                place = item.row_index - first
                if place >= len(images):
                    await self._proposals.finish_items([item.id], failed=True, error="The image is gone")
                    continue
                out.append(ClaimedItem(split, item.row_index, image=images[place]))
        return out

    # ---- the results

    async def results(
        self,
        actor: Actor,
        owner: str,
        name: str,
        lease: uuid.UUID,
        proposals: list[ProposalItem],
        failures: list[Failure],
    ) -> Outcome:
        """What a preannotator made of a batch. The proposals are checked and kept like any others; a row it says it
        could not do, or whose proposal is not valid, failed. A row of the lease that is in neither stays under its
        lease, and is given again when it ends. Sending the same results twice changes nothing."""
        found = await self._preannotators.own(actor, owner, name)
        await self._preannotators.touch(found)
        given = await self._proposals.of_lease(lease)
        if not given:
            raise LeaseNotFound
        run = await self._proposals.run(given[0].run_id)
        if run is None or run.preannotator_id != found.id:
            raise LeaseNotFound
        held = [i for i in given if i.status == "leased"]
        if not held:  # the same results again: everything was done already
            return Outcome(0, 0, [], 0, run.status)
        if run.status not in (QUEUED, RUNNING):
            raise RunNotRunning
        by_row = {(i.split, i.row_index): i for i in held}
        launcher = Actor(user_id=run.started_by, username=run.started_by_username)
        task, dataset, _ = await self._annotations.load(launcher, run.task_id)
        known = [(n, p) for n, p in enumerate(proposals) if (p.split, p.row_index) in by_row]
        rejected: list[tuple[int, str]] = [
            (n, "This row is not in the lease") for n, p in enumerate(proposals) if (p.split, p.row_index) not in by_row
        ]
        skipped = kept = 0
        if known:
            stored = await self._runs.store(run, task, dataset, [p for _, p in known])
            skipped, kept = stored.skipped, stored.created + stored.replaced
            refused = dict(stored.rejected)  # by their place among the known ones
            rejected += [(known[i][0], message) for i, message in stored.rejected]
            ok = [by_row[(p.split, p.row_index)].id for i, (_, p) in enumerate(known) if i not in refused]
            await self._proposals.finish_items(ok, failed=False)
            for i, message in refused.items():
                _, p = known[i]
                await self._proposals.finish_items(
                    [by_row[(p.split, p.row_index)].id], failed=True, error=message[:MAX_ERROR]
                )
        failed = 0
        for f in failures:
            item = by_row.get((f.split, f.row_index))
            if item is not None and item.status == "leased":
                await self._proposals.finish_items([item.id], failed=True, error=f.message[:MAX_ERROR])
                failed += 1
        await self._proposals.flush()
        await self._finish_if_done(run)
        await self._proposals.commit()
        return Outcome(kept, skipped, rejected, failed, run.status)

    async def _finish_if_done(self, run: PreannotationRun) -> None:
        """A run with no row left to do is done, or failed when not one row could be done."""
        if run.status not in (QUEUED, RUNNING):
            return
        counts = (await self._proposals.item_counts([run.id])).get(run.id, {})
        if counts.get("todo", 0) or counts.get("leased", 0):
            return
        if counts.get("failed", 0) and not counts.get("done", 0):
            run.status, run.error = FAILED, "Not one row could be done"
        else:
            run.status = DONE

    # ---- the sweep

    async def sweep(self) -> int:
        """Gives up the runs whose preannotator has been gone for too long, and closes the ones with nothing left to
        do. Returns how many runs changed."""
        limit = _now() - timedelta(seconds=settings.PREANNOTATION_ABANDON_AFTER_SECONDS)
        runs = await self._proposals.open_runs()
        who = await self._proposals.preannotators([r.preannotator_id for r in runs if r.preannotator_id is not None])
        changed = 0
        for run in runs:
            before = run.status
            found: Preannotator | None = who.get(run.preannotator_id) if run.preannotator_id else None
            gone = found is None or (found.left_at or found.last_seen_at) < limit
            await self._finish_if_done(run)
            if run.status == before and gone:
                run.status, run.error = FAILED, "The preannotator is gone"
            changed += run.status != before
        await self._proposals.commit()
        return changed


__all__ = ["Claim", "ClaimedItem", "Failure", "Outcome", "PreannotationQueue", "Selection"]
