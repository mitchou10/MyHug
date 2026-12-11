import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.models import (
    AnnotationLabel,
    AnnotationTask,
    PreannotationItem,
    PreannotationRun,
    Proposal,
    ProposalDecision,
)
from app.models.annotation import OPEN, SUBMITTED, VALUE_TYPES
from app.models.preannotation import DELETED, DONE, QUEUED, RUNNING, STOPPED
from app.repositories.annotations import AnnotationRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.repositories.preannotations import BANDS, BandCounts, ModelCounts, PreannotationRepository
from app.services.actor import Actor
from app.services.annotations import (
    ANNOTATORS,
    COLUMNAR,
    MAX_CAPTION,
    MAX_CAPTIONS,
    MAX_FORMATS,
    MAX_TEXT,
    MAX_WRITTEN,
    AnnotationService,
    AnswerBody,
    AnswerView,
    CellInput,
    ColumnInput,
    KeyframeInput,
    KeypointInput,
    ObjectInput,
    PairInput,
    RegionInput,
    SpanInput,
    TrackInput,
    modality_of,
)
from app.services.dataset_access import EDITORS
from app.services.errors import (
    InvalidRun,
    InvalidTask,
    LabelNotFound,
    NotAllowed,
    ProposalDecided,
    ProposalNotFound,
    RunInProgress,
    RunNotFound,
    RunNotRunning,
    TaskClosed,
    TaskNotFound,
)
from app.services.preannotators import is_online
from app.services.proposal_diff import payload_of

# The kinds of task a model can propose an answer for: the ones that are answered row by row.
PROPOSABLE = (
    "text_to_text",
    "preference",
    "classification",
    "ner",
    "qa",
    "row_label",
    "regression",
    "cell_review",
    "image_classification",
    "image_caption",
    "image_vqa",
    "image_rating",
    "image_detection",
    "image_segmentation",
    "image_polyline",
    "image_keypoints",
    "column_schema",
    "audio_classification",
    "audio_caption",
    "audio_rating",
    "audio_segments",
    "audio_transcription",
    "video_classification",
    "video_caption",
    "video_rating",
    "video_segments",
    "video_tracking",
    "timeseries_classification",
    "timeseries_caption",
    "timeseries_rating",
    "timeseries_segments",
)
MAX_BATCH = 2000
MAX_PARAMS_BYTES = 10_000
MAX_FAILURES = 200  # the rows that failed that are told with their reason
# What a person may do to a run that is not deleted.
MOVES = {QUEUED: (STOPPED,), RUNNING: (STOPPED, DONE), STOPPED: (RUNNING, DONE), DONE: (RUNNING,)}
# A run given to a preannotator is done when its rows are: nobody says so, and it cannot be opened again.
QUEUE_MOVES = {QUEUED: (STOPPED,), RUNNING: (STOPPED,), STOPPED: (RUNNING,)}


@dataclass(frozen=True)
class ProposalItem:
    """What a model says of one row of a split."""

    split: str
    row_index: int
    body: AnswerBody
    confidence: float | None = None


@dataclass(frozen=True)
class RunView:
    run: PreannotationRun
    # The proposals the run holds, how many of them are still the ones shown, and what people decided of them.
    proposals: int
    active: int
    decisions: dict[str, int]
    can_edit: bool
    # A run given to a preannotator: who, and how its rows are (`todo`, `leased`, `done`, `failed`).
    preannotator: str | None = None
    queue: dict[str, int] | None = None
    # Whether that preannotator is there now (not left, heard of lately); None for a run that is not given to one.
    online: bool | None = None


@dataclass(frozen=True)
class BatchResult:
    created: int
    replaced: int
    # Rows somebody already decided on: what the model said of them no longer changes.
    skipped: int
    # The items that are not valid, by their place in the batch.
    rejected: list[tuple[int, str]] = field(default_factory=list)


@dataclass(frozen=True)
class BandStats:
    """How a model does when it is this sure of itself: to choose a threshold of confidence."""

    low: float
    high: float
    decided: int
    accepted: int
    edited: int
    rejected: int
    accept_rate: float


@dataclass(frozen=True)
class ModelStats:
    model: str
    version: str
    decided: int
    accepted: int
    edited: int
    rejected: int
    # The share of the decided proposals that were kept as they were, corrected, or rejected.
    accept_rate: float
    edit_rate: float
    reject_rate: float
    # (accepted + edited / 2) / decided: a corrected proposal still saved half of the work.
    score: float
    # How much was redone of the corrected proposals, from 0 to 1.
    mean_edit_score: float | None
    mean_decision_ms: float | None
    # By band of confidence (only the bands where something was decided).
    bands: list[BandStats] = field(default_factory=list)


@dataclass(frozen=True)
class Stats:
    models: list[ModelStats]
    # What the numbers cover: everybody's decisions (the people who edit the task) or only mine.
    mine_only: bool


def body_of(payload: dict[str, Any]) -> AnswerBody:
    """The answer a proposal holds: what `payload_of` wrote, read back."""
    spans = payload.get("spans")
    pairs = payload.get("pairs")
    cells = payload.get("cells")
    objects = payload.get("objects")
    keypoints = payload.get("keypoints")
    column = payload.get("column")
    regions = payload.get("regions")
    tracks = payload.get("tracks")
    return AnswerBody(
        label_id=uuid.UUID(payload["label_id"]) if payload.get("label_id") else None,
        reason=payload.get("reason"),
        value=Decimal(payload["value"]) if payload.get("value") is not None else None,
        spans=None
        if spans is None
        else [
            SpanInput(uuid.UUID(s["label_id"]), s["start"], s["end"], s.get("value"), s.get("reason")) for s in spans
        ],
        pairs=None
        if pairs is None
        else [
            PairInput(
                p["question"],
                p.get("answer") or "",
                tuple(p["answer_span"]) if p.get("answer_span") else None,
                tuple((a, b) for a, b in p.get("sources", [])),
                p.get("reason"),
            )
            for p in pairs
        ],
        cells=None
        if cells is None
        else [
            CellInput(c["column"], uuid.UUID(c["issue_label_id"]), c.get("corrected_value"), c.get("reason"))
            for c in cells
        ],
        labels=None if payload.get("labels") is None else [uuid.UUID(i) for i in payload["labels"]],
        captions=payload.get("captions"),
        column=None
        if column is None
        else ColumnInput(
            column["name"],
            uuid.UUID(column["role_label_id"]) if column.get("role_label_id") else None,
            column.get("value_type") or "text",
            tuple(column.get("formats") or ()),
            column.get("unit"),
            column.get("description") or "",
        ),
        objects=None
        if objects is None
        else [
            ObjectInput(uuid.UUID(o["label_id"]), [(x, y) for x, y in o["points"]], o.get("reason")) for o in objects
        ],
        keypoints=None
        if keypoints is None
        else [
            KeypointInput(k["instance"], uuid.UUID(k["label_id"]), k["x"], k["y"], bool(k.get("occluded")))
            for k in keypoints
        ],
        regions=None
        if regions is None
        else [
            RegionInput(
                Decimal(r["start"]),
                Decimal(r["end"]),
                r.get("track") or 0,
                [uuid.UUID(i) for i in r.get("label_ids") or []],
                r.get("text"),
                r.get("reason"),
            )
            for r in regions
        ],
        tracks=None
        if tracks is None
        else [
            TrackInput(
                uuid.UUID(t["label_id"]),
                [
                    KeyframeInput(
                        Decimal(k["t"]), (k["box"][0], k["box"][1], k["box"][2], k["box"][3]), bool(k.get("outside"))
                    )
                    for k in t["keyframes"]
                ],
                t.get("reason"),
            )
            for t in tracks
        ],
    )


def _band(row: BandCounts) -> BandStats:
    return BandStats(
        low=row.band / BANDS,
        high=(row.band + 1) / BANDS,
        decided=row.decided,
        accepted=row.accepted,
        edited=row.edited,
        rejected=row.rejected,
        accept_rate=row.accepted / (row.decided or 1),
    )


def _check_column(column: ColumnInput, labels: dict[uuid.UUID, AnnotationLabel], expected: str | None) -> None:
    """What a description of a column must hold: the column that is at this place, a role of the task, a known type."""
    if expected is None or column.name != expected:
        raise InvalidRun("The column is not the one at this place of the table")
    if column.role_label_id is not None and column.role_label_id not in labels:
        raise InvalidRun("This role is not a label of the task")
    if column.value_type not in VALUE_TYPES:
        raise InvalidRun(f"The type of a value is one of: {', '.join(VALUE_TYPES)}")
    formats = [" ".join(f.split()) for f in column.formats]
    if len(formats) > MAX_FORMATS or any(not f or len(f) > MAX_TEXT for f in formats):
        raise InvalidRun(f"A column has at most {MAX_FORMATS} formats, of {MAX_TEXT} characters at most")
    if len(" ".join((column.unit or "").split())) > 50:
        raise InvalidRun("A unit has at most 50 characters")
    if len(column.description) > 1000:
        raise InvalidRun("A description has at most 1000 characters")


def _stats(row: ModelCounts, bands: list[BandCounts]) -> ModelStats:
    n = row.decided or 1
    return ModelStats(
        bands=[_band(b) for b in bands if (b.model, b.version) == (row.model, row.version)],
        model=row.model,
        version=row.version,
        decided=row.decided,
        accepted=row.accepted,
        edited=row.edited,
        rejected=row.rejected,
        accept_rate=row.accepted / n,
        edit_rate=row.edited / n,
        reject_rate=row.rejected / n,
        score=(row.accepted + row.edited / 2) / n,
        mean_edit_score=row.mean_edit_score,
        mean_decision_ms=row.mean_decision_ms,
    )


class PreannotationService:
    """The proposals of models, kept apart from the answers. The platform runs no model: someone who does opens a
    run, sends what the model said row by row, and people decide. A proposal is never counted, exported or compared
    as an answer; only the answer a person gives (or accepts) is."""

    def __init__(
        self,
        annotations: AnnotationService,
        labels: AnnotationRepository,
        proposals: PreannotationRepository,
        versions: DatasetVersionRepository,
    ) -> None:
        self._annotations = annotations
        self._labels = labels
        self._proposals = proposals
        self._versions = versions

    # ---- finding things

    async def _task(self, actor: Actor, task_id: uuid.UUID, *, edit: bool) -> tuple[AnnotationTask, Any, str | None]:
        task, dataset, role = await self._annotations.load(actor, task_id)
        if role not in (EDITORS if edit else ANNOTATORS):
            raise NotAllowed
        if task.type not in PROPOSABLE:
            raise InvalidRun("A model cannot propose an answer for this kind of task")
        return task, dataset, role

    async def _run(self, actor: Actor, run_id: uuid.UUID, *, edit: bool) -> tuple[PreannotationRun, AnnotationTask]:
        run = await self._proposals.run(run_id)
        if run is None or run.status == DELETED:
            raise RunNotFound
        task, _, _ = await self._task(actor, run.task_id, edit=edit)
        return run, task

    async def _view(self, run: PreannotationRun, can_edit: bool) -> RunView:
        return (await self._views([run], can_edit))[0]

    async def _views(self, runs: list[PreannotationRun], can_edit: bool) -> list[RunView]:
        ids = [r.id for r in runs]
        proposals = await self._proposals.proposal_counts(ids)
        decisions = await self._proposals.decision_counts(ids)
        items = await self._proposals.item_counts([r.id for r in runs if r.preannotator_id is not None])
        who = await self._proposals.preannotators([r.preannotator_id for r in runs if r.preannotator_id is not None])
        views = []
        for r in runs:
            given = who.get(r.preannotator_id) if r.preannotator_id is not None else None
            counts = items.get(r.id, {})
            views.append(
                RunView(
                    r,
                    *proposals.get(r.id, (0, 0)),
                    decisions.get(r.id, {}),
                    can_edit,
                    f"{given.owner}/{given.name}" if given is not None else None,
                    {s: counts.get(s, 0) for s in ("todo", "leased", "done", "failed")}
                    if r.preannotator_id is not None
                    else None,
                    (given.left_at is None and is_online(given)) if given is not None else None,
                )
            )
        return views

    # ---- runs

    async def start(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        *,
        model: str,
        version: str,
        expected: int | None,
        params: dict[str, Any],
    ) -> RunView:
        """Opens a run: the model and its version are named, so that what people decide can be told by version."""
        task, _, _ = await self._task(actor, task_id, edit=True)
        model, version = " ".join(model.split()), " ".join(version.split())
        if not model:
            raise InvalidRun("A run names its model")
        if len(str(params)) > MAX_PARAMS_BYTES:
            raise InvalidRun("The parameters of a run are small notes, not data")
        run = PreannotationRun(
            task_id=task.id,
            model=model,
            version=version,
            expected=expected,
            params=params,
            started_by=actor.user_id,
            started_by_username=actor.username,
        )
        self._proposals.add_run(run)
        await self._proposals.commit()
        return await self._view(run, True)

    async def views_of(self, runs: list[PreannotationRun], can_edit: bool) -> list[RunView]:
        return await self._views(runs, can_edit)

    async def runs(self, actor: Actor, task_id: uuid.UUID) -> list[RunView]:
        _, _, role = await self._task(actor, task_id, edit=False)
        return await self._views(await self._proposals.runs_of(task_id), role in EDITORS)

    async def get(self, actor: Actor, run_id: uuid.UUID) -> RunView:
        run, _ = await self._run(actor, run_id, edit=False)
        _, _, role = await self._annotations.load(actor, run.task_id)
        return await self._view(run, role in EDITORS)

    async def move(self, actor: Actor, run_id: uuid.UUID, status: str) -> RunView:
        """Stops a run, resumes it, or says it is done."""
        run, _ = await self._run(actor, run_id, edit=True)
        if status != run.status:
            moves = QUEUE_MOVES if run.preannotator_id is not None else MOVES
            if status not in moves.get(run.status, ()):
                raise InvalidRun(f"A run that is {run.status} cannot become {status}")
            if run.preannotator_id is not None and status == RUNNING:
                if await self._proposals.busy_run(run.task_id, run.id) is not None:
                    raise RunInProgress
            run.status = status
            await self._proposals.commit()
            await self._proposals.refresh(run)
        return await self._view(run, True)

    async def failures(self, actor: Actor, run_id: uuid.UUID) -> list[PreannotationItem]:
        """The rows of a run given to a preannotator that could not be done, with why (the first ones)."""
        run, _ = await self._run(actor, run_id, edit=True)
        return await self._proposals.failed_items(run.id, MAX_FAILURES)

    async def delete(self, actor: Actor, run_id: uuid.UUID) -> None:
        """Takes a run away with its proposals. What people decided stays, and so do the statistics of the model."""
        run, _ = await self._run(actor, run_id, edit=True)
        await self._proposals.delete_run(run)
        await self._proposals.commit()

    # ---- proposals

    async def send(self, actor: Actor, run_id: uuid.UUID, items: list[ProposalItem]) -> BatchResult:
        """A batch of proposals. Sending a row again replaces what the run said of it (unless somebody decided on it
        already), so a batch that failed halfway is sent again whole. An item that is not valid is told and left out;
        the others are kept."""
        run, task = await self._run(actor, run_id, edit=True)
        if run.status != RUNNING:
            raise RunNotRunning
        if run.preannotator_id is not None:
            raise InvalidRun("The proposals of this run come from its preannotator")
        _, dataset, _ = await self._annotations.load(actor, task.id)
        return await self.store(run, task, dataset, items)

    async def store(
        self, run: PreannotationRun, task: AnnotationTask, dataset: Any, items: list[ProposalItem]
    ) -> BatchResult:
        """Checks and keeps the proposals of a batch: what `send` and the results of a preannotator share."""
        if not items or len(items) > MAX_BATCH:
            raise InvalidRun(f"A batch has between 1 and {MAX_BATCH} proposals")
        sizes = await self._annotations.row_counts(task, dataset)
        names = await self._annotations.column_names(dataset) if task.type in COLUMNAR else []
        labels = {label.id: label for label in await self._labels.labels(task.id)}
        rejected: list[tuple[int, str]] = []
        kept: dict[tuple[str, int], dict[str, Any]] = {}
        for place, item in enumerate(items):
            key = (item.split, item.row_index)
            try:
                if item.split not in sizes or item.row_index >= sizes[item.split]:
                    raise InvalidRun("The dataset has no such row")
                if key in kept:
                    raise InvalidRun("This row is in the batch twice")
                self._check(task, labels, item.body, names[item.row_index] if names else None)
            except InvalidRun as error:
                rejected.append((place, str(error)))
                continue
            kept[key] = {
                "split": item.split,
                "row_index": item.row_index,
                "payload": payload_of(item.body),
                "confidence": item.confidence,
            }
        rows = list(kept)
        decided = await self._proposals.decided_rows(run.id, rows) if rows else set()
        existing = await self._proposals.existing_rows(run.id, rows) if rows else set()
        todo = [v for k, v in kept.items() if k not in decided]
        if todo:
            await self._proposals.put_proposals(run, todo)
        await self._proposals.commit()
        replaced = len([k for k in kept if k in existing and k not in decided])
        return BatchResult(len(todo) - replaced, replaced, len(decided), rejected)

    @staticmethod
    def _check(
        task: AnnotationTask, labels: dict[uuid.UUID, AnnotationLabel], body: AnswerBody, column: str | None = None
    ) -> None:
        """What a proposal must hold, by kind of task. The offsets and the text are checked when a person validates
        it (that is when the text of the row is read), but the labels and the shape are checked here."""
        used = {
            "label_id": body.label_id is not None,
            "value": body.value is not None,
            "spans": body.spans is not None,
            "pairs": body.pairs is not None,
            "cells": body.cells is not None,
            "labels": body.labels is not None,
            "captions": body.captions is not None,
            "objects": body.objects is not None,
            "keypoints": body.keypoints is not None,
            "column": body.column is not None,
            "regions": body.regions is not None,
            "tracks": body.tracks is not None,
        }
        wanted = {
            "classification": "label_id",
            "row_label": "label_id",
            "regression": "value",
            "ner": "spans",
            "qa": "pairs",
            "cell_review": "cells",
            "image_classification": "labels" if task.config.get("multiple") else "label_id",
            "image_caption": "captions",
            "text_to_text": "captions",
            "preference": "label_id",
            "image_vqa": "pairs",
            "image_rating": "value",
            "image_detection": "objects",
            "image_segmentation": "objects",
            "image_polyline": "objects",
            "image_keypoints": "keypoints",
            "column_schema": "column",
            "audio_classification": "labels" if task.config.get("multiple") else "label_id",
            "audio_caption": "captions",
            "audio_rating": "value",
            "audio_segments": "regions",
            "audio_transcription": "regions",
            "video_classification": "labels" if task.config.get("multiple") else "label_id",
            "video_caption": "captions",
            "video_rating": "value",
            "video_segments": "regions",
            "video_tracking": "tracks",
            "timeseries_classification": "labels" if task.config.get("multiple") else "label_id",
            "timeseries_caption": "captions",
            "timeseries_rating": "value",
            "timeseries_segments": "regions",
        }[task.type]
        if [k for k, v in used.items() if v] != [wanted]:
            raise InvalidRun(f"A proposal for this task holds {wanted} and nothing else")
        if body.label_id is not None and body.label_id not in labels:
            raise InvalidRun("This label is not in the task")
        if body.value is not None:
            low, high = task.config["min"], task.config["max"]
            if not body.value.is_finite() or not low <= body.value <= high:
                raise InvalidRun(f"The number lies within the scale: {low} to {high}")
        if body.spans is not None and (not body.spans or any(s.label_id not in labels for s in body.spans)):
            raise InvalidRun("Passages need labels of the task")
        if body.spans is not None and any(not 0 <= s.start < s.end for s in body.spans):
            raise InvalidRun("A passage starts before it ends")
        if body.pairs is not None and (not body.pairs or any(not p.question.strip() for p in body.pairs)):
            raise InvalidRun("A proposal asks at least one question")
        if body.labels is not None and (not body.labels or any(i not in labels for i in body.labels)):
            raise InvalidRun("An image has at least one label, and they are labels of the task")
        if body.captions is not None and task.type == "text_to_text":
            kept = [c.strip() for c in body.captions if c.strip()]
            most = int(task.config.get("max_answers") or 1)
            if not kept or len(kept) != len(body.captions) or len(kept) > most:
                raise InvalidRun(f"A proposal holds 1 to {most} texts that say something")
            if any(len(c) > MAX_WRITTEN for c in kept):
                raise InvalidRun(f"A text has at most {MAX_WRITTEN} characters")
        elif body.captions is not None:
            kept = [c.strip() for c in body.captions if c.strip()]
            if not kept or len(kept) != len(body.captions) or len(kept) > MAX_CAPTIONS:
                raise InvalidRun(
                    f"A proposal describes the image with 1 to {MAX_CAPTIONS} descriptions that say something"
                )
            if any(len(c) > MAX_CAPTION for c in kept):
                raise InvalidRun(f"A description has at most {MAX_CAPTION} characters")
        if task.type == "image_vqa" and body.pairs is not None and any(p.answer_span or p.sources for p in body.pairs):
            raise InvalidRun("An image has no passages: the answer is a text")
        try:
            if body.objects is not None:
                AnnotationService._objects(task, body.objects, labels)  # noqa: SLF001 - what an answer is held to
            if body.keypoints is not None:
                AnnotationService._keypoints(body.keypoints, labels)  # noqa: SLF001
            if body.regions is not None:
                # The length of the element is read when a person validates it: here, the rest of the rules.
                if not body.regions or len(AnnotationService._regions(task, body.regions, labels, None)) != len(
                    body.regions
                ):  # noqa: SLF001
                    raise InvalidRun(
                        "A proposal holds regions that say something: a label, or a text for a transcription"
                    )
            if body.tracks is not None:
                # The length of the video is read when a person validates it: here, the rest of the rules.
                if not body.tracks:
                    raise InvalidRun("A proposal follows at least one object")
                AnnotationService._object_tracks(body.tracks, labels, None)  # noqa: SLF001
        except (InvalidTask, LabelNotFound) as error:
            raise InvalidRun(str(error)) from error
        if body.column is not None:
            _check_column(body.column, labels, column)
        if body.cells is not None and (not body.cells or any(c.issue_label_id not in labels for c in body.cells)):
            raise InvalidRun("Cells need issues of the task")

    # ---- decisions

    async def _open(self, actor: Actor, proposal_id: uuid.UUID) -> tuple[Proposal, AnnotationTask, Any]:
        proposal = await self._proposals.proposal(proposal_id)
        if proposal is None:
            raise ProposalNotFound
        try:
            task, dataset, role = await self._annotations.load(actor, proposal.task_id)
        except TaskNotFound as error:  # a task the person cannot see: the proposal does not exist for them
            raise ProposalNotFound from error
        if role not in ANNOTATORS:
            raise NotAllowed
        if task.status != OPEN:
            raise TaskClosed
        return proposal, task, dataset

    async def reject(self, actor: Actor, proposal_id: uuid.UUID, *, decision_ms: int | None = None) -> ProposalDecision:
        """ "This proposal is wrong": it is not shown to me again, and the model's statistics count it."""
        proposal, task, dataset = await self._open(actor, proposal_id)
        if await self._proposals.decision(proposal.id, actor.user_id) is not None:
            raise ProposalDecided
        run = await self._proposals.run(proposal.run_id)
        if run is None:
            raise ProposalNotFound
        decision = ProposalDecision(
            proposal_id=proposal.id,
            run_id=run.id,
            task_id=task.id,
            annotator=actor.user_id,
            outcome="rejected",
            model=run.model,
            version=run.version,
            task_type=task.type,
            modality=modality_of(task.type),
            language=dataset.language,
            confidence=proposal.confidence,
            edit_score=None,
            decision_ms=decision_ms,
        )
        self._proposals.add_decision(decision)
        await self._proposals.commit()
        return decision

    async def accept(self, actor: Actor, proposal_id: uuid.UUID, *, decision_ms: int | None = None) -> AnswerView:
        """ "This proposal is right": it becomes my answer, as it was, and the decision is recorded."""
        proposal, task, _ = await self._open(actor, proposal_id)
        if task.type in COLUMNAR:
            raise InvalidRun(
                "A description of a column is kept by describing the column: PUT /api/tasks/{id}/columns/{name} with "
                "its `proposal_id`"
            )
        return await self._annotations.answer(
            actor,
            task.id,
            proposal.split,
            proposal.row_index,
            body=body_of(proposal.payload),
            status=SUBMITTED,
            proposal_id=proposal.id,
            decision_ms=decision_ms,
        )

    # ---- statistics

    async def stats(self, actor: Actor, task_id: uuid.UUID) -> Stats:
        """What people decided of the proposals of each version of a model. The people who edit the task see
        everybody's decisions; an annotator sees only their own: nobody sees how fast another one accepts."""
        _, _, role = await self._task(actor, task_id, edit=False)
        mine_only = role not in EDITORS
        rows = await self._proposals.stats(task_id, actor.user_id if mine_only else None)
        bands = await self._proposals.bands(task_id, actor.user_id if mine_only else None)
        return Stats([_stats(r, bands) for r in rows], mine_only)
