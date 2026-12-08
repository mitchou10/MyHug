import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, delete, exists, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import Annotation, PreannotationItem, PreannotationRun, Preannotator, Proposal, ProposalDecision
from app.models.preannotation import (
    ACTIVE,
    DELETED,
    ITEM_DONE,
    ITEM_FAILED,
    LEASED,
    QUEUED,
    RUNNING,
    SUPERSEDED,
    TODO,
)
from app.repositories.base import Repository


@dataclass(frozen=True)
class ModelCounts:
    """What was decided of the proposals of one version of a model."""

    model: str
    version: str
    decided: int
    accepted: int
    edited: int
    rejected: int
    mean_edit_score: float | None
    mean_decision_ms: float | None


BANDS = 5  # the confidence is told by fifths: 0-0.2, 0.2-0.4... (the last one holds 1)


@dataclass(frozen=True)
class BandCounts:
    """What was decided of the proposals of a version of a model that were this sure."""

    model: str
    version: str
    band: int
    decided: int
    accepted: int
    edited: int
    rejected: int


class PreannotationRepository(Repository):
    # ---- runs

    def add_run(self, run: PreannotationRun) -> None:
        self._db.add(run)

    async def run(self, run_id: uuid.UUID) -> PreannotationRun | None:
        return await self._db.get(PreannotationRun, run_id)

    async def refresh(self, run: PreannotationRun) -> None:
        await self._db.refresh(run)

    async def runs_of(self, task_id: uuid.UUID) -> list[PreannotationRun]:
        result = await self._db.execute(
            select(PreannotationRun)
            .where(PreannotationRun.task_id == task_id, PreannotationRun.status != DELETED)
            .order_by(PreannotationRun.created_at.desc(), PreannotationRun.id)
        )
        return list(result.scalars())

    async def busy_run(self, task_id: uuid.UUID, except_id: uuid.UUID | None = None) -> PreannotationRun | None:
        """A run given to a preannotator that is waiting or going on for this task (only one at a time)."""
        query = select(PreannotationRun).where(
            PreannotationRun.task_id == task_id,
            PreannotationRun.preannotator_id.is_not(None),
            PreannotationRun.status.in_((QUEUED, RUNNING)),
        )
        if except_id is not None:
            query = query.where(PreannotationRun.id != except_id)
        return (await self._db.execute(query.limit(1))).scalar_one_or_none()

    async def runs_given_since(self, task_id: uuid.UUID, since: datetime) -> int:
        """How many runs given to a preannotator this task had since then, whatever became of them."""
        return (
            await self._db.scalar(
                select(func.count())
                .select_from(PreannotationRun)
                .where(
                    PreannotationRun.task_id == task_id,
                    PreannotationRun.preannotator_id.is_not(None),
                    PreannotationRun.created_at >= since,
                )
            )
            or 0
        )

    async def runs_to_do(self, preannotator_id: uuid.UUID) -> list[PreannotationRun]:
        """The runs a preannotator has to work on, the oldest first."""
        result = await self._db.execute(
            select(PreannotationRun)
            .where(PreannotationRun.preannotator_id == preannotator_id, PreannotationRun.status.in_((QUEUED, RUNNING)))
            .order_by(PreannotationRun.created_at, PreannotationRun.id)
        )
        return list(result.scalars())

    async def open_runs(self) -> list[PreannotationRun]:
        """Every run given to a preannotator that is waiting or going on."""
        result = await self._db.execute(
            select(PreannotationRun).where(
                PreannotationRun.preannotator_id.is_not(None), PreannotationRun.status.in_((QUEUED, RUNNING))
            )
        )
        return list(result.scalars())

    async def preannotators(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, Preannotator]:
        if not ids:
            return {}
        result = await self._db.execute(select(Preannotator).where(Preannotator.id.in_(ids)))
        return {p.id: p for p in result.scalars()}

    # ---- the rows of a run given to a preannotator

    async def add_items(self, run_id: uuid.UUID, rows: list[tuple[str, int]]) -> None:
        for start in range(0, len(rows), 5000):
            await self._db.execute(
                pg_insert(PreannotationItem).values(
                    [{"run_id": run_id, "split": s, "row_index": r} for s, r in rows[start : start + 5000]]
                )
            )

    async def item_counts(self, run_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
        if not run_ids:
            return {}
        result = await self._db.execute(
            select(PreannotationItem.run_id, PreannotationItem.status, func.count())
            .where(PreannotationItem.run_id.in_(run_ids))
            .group_by(PreannotationItem.run_id, PreannotationItem.status)
        )
        counts: dict[uuid.UUID, dict[str, int]] = {}
        for run_id, status, number in result.all():
            counts.setdefault(run_id, {})[status] = number
        return counts

    async def failed_items(self, run_id: uuid.UUID, limit: int) -> list[PreannotationItem]:
        result = await self._db.execute(
            select(PreannotationItem)
            .where(PreannotationItem.run_id == run_id, PreannotationItem.status == ITEM_FAILED)
            .order_by(PreannotationItem.split, PreannotationItem.row_index)
            .limit(limit)
        )
        return list(result.scalars())

    async def give_up_leases(self, run_id: uuid.UUID, now: datetime, max_tries: int) -> None:
        """Rows whose lease ended after the last try they had: they failed."""
        await self._db.execute(
            update(PreannotationItem)
            .where(
                PreannotationItem.run_id == run_id,
                PreannotationItem.status == LEASED,
                PreannotationItem.lease_until < now,
                PreannotationItem.tries >= max_tries,
            )
            .values(status=ITEM_FAILED, error="The preannotator did not answer in time")
        )

    async def free_items(self, run_id: uuid.UUID, now: datetime, limit: int) -> list[PreannotationItem]:
        """The next rows to take: not taken yet, or whose lease ended. Locked, so that two claims never get the same."""
        result = await self._db.execute(
            select(PreannotationItem)
            .where(
                PreannotationItem.run_id == run_id,
                or_(
                    PreannotationItem.status == TODO,
                    and_(PreannotationItem.status == LEASED, PreannotationItem.lease_until < now),
                ),
            )
            .order_by(PreannotationItem.split, PreannotationItem.row_index)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(result.scalars())

    async def of_lease(self, lease: uuid.UUID) -> list[PreannotationItem]:
        """The rows given under a lease, whatever became of them since (so that the same results can come twice)."""
        result = await self._db.execute(
            select(PreannotationItem).where(PreannotationItem.lease_token == lease).with_for_update()
        )
        return list(result.scalars())

    async def answered(self, task_id: uuid.UUID, rows: list[tuple[str, int]]) -> set[tuple[str, int]]:
        """The rows among these that somebody answered for good."""
        if not rows:
            return set()
        result = await self._db.execute(
            select(Annotation.split, Annotation.row_index)
            .where(
                Annotation.task_id == task_id,
                Annotation.status == "submitted",
                tuple_(Annotation.split, Annotation.row_index).in_(rows),
            )
            .distinct()
        )
        return {(s, r) for s, r in result.all()}

    async def answered_rows(self, task_id: uuid.UUID) -> set[tuple[str, int]]:
        result = await self._db.execute(
            select(Annotation.split, Annotation.row_index)
            .where(Annotation.task_id == task_id, Annotation.status == "submitted")
            .distinct()
        )
        return {(s, r) for s, r in result.all()}

    async def finish_items(self, ids: list[uuid.UUID], *, failed: bool, error: str | None = None) -> None:
        if ids:
            await self._db.execute(
                update(PreannotationItem)
                .where(PreannotationItem.id.in_(ids))
                .values(status=ITEM_FAILED if failed else ITEM_DONE, error=error)
            )

    async def proposal_counts(self, run_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
        """For each run: the proposals it holds, and how many of them are still the active ones."""
        result = await self._db.execute(
            select(Proposal.run_id, func.count(), func.count().filter(Proposal.status == ACTIVE))
            .where(Proposal.run_id.in_(run_ids))
            .group_by(Proposal.run_id)
        )
        return {run_id: (total, active) for run_id, total, active in result.all()}

    async def decision_counts(self, run_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
        result = await self._db.execute(
            select(ProposalDecision.run_id, ProposalDecision.outcome, func.count())
            .where(ProposalDecision.run_id.in_(run_ids))
            .group_by(ProposalDecision.run_id, ProposalDecision.outcome)
        )
        counts: dict[uuid.UUID, dict[str, int]] = {}
        for run_id, outcome, number in result.all():
            counts.setdefault(run_id, {})[outcome] = number
        return counts

    async def delete_run(self, run: PreannotationRun) -> None:
        """The proposals go, with their run's content; the run stays as a memory, and the decisions are untouched."""
        await self._db.execute(delete(Proposal).where(Proposal.run_id == run.id))
        run.status = DELETED

    # ---- proposals

    async def proposal(self, proposal_id: uuid.UUID) -> Proposal | None:
        return await self._db.get(Proposal, proposal_id)

    async def existing_rows(self, run_id: uuid.UUID, rows: list[tuple[str, int]]) -> set[tuple[str, int]]:
        result = await self._db.execute(
            select(Proposal.split, Proposal.row_index).where(
                Proposal.run_id == run_id, tuple_(Proposal.split, Proposal.row_index).in_(rows)
            )
        )
        return {(split, row) for split, row in result.all()}

    async def decided_rows(self, run_id: uuid.UUID, rows: list[tuple[str, int]]) -> set[tuple[str, int]]:
        """The rows of this run that somebody already decided on: what the model said of them no longer changes."""
        result = await self._db.execute(
            select(Proposal.split, Proposal.row_index)
            .where(Proposal.run_id == run_id, tuple_(Proposal.split, Proposal.row_index).in_(rows))
            .where(exists().where(ProposalDecision.proposal_id == Proposal.id))
        )
        return {(split, row) for split, row in result.all()}

    async def put_proposals(self, run: PreannotationRun, items: list[dict[str, Any]]) -> None:
        """The proposals of a batch: new, or replacing the ones this run already made for the same rows. The active
        proposals that other runs made for these rows are superseded: the last one to speak is the one shown."""
        rows = [(i["split"], i["row_index"]) for i in items]
        await self._db.execute(
            update(Proposal)
            .where(
                Proposal.task_id == run.task_id,
                Proposal.status == ACTIVE,
                Proposal.run_id != run.id,
                tuple_(Proposal.split, Proposal.row_index).in_(rows),
            )
            .values(status=SUPERSEDED)
        )
        insert = pg_insert(Proposal).values(
            [{**i, "run_id": run.id, "task_id": run.task_id, "status": ACTIVE} for i in items]
        )
        await self._db.execute(
            insert.on_conflict_do_update(
                constraint="uq_proposals_run_row",
                set_={"payload": insert.excluded.payload, "confidence": insert.excluded.confidence, "status": ACTIVE},
            )
        )

    @staticmethod
    def _sure(min_confidence: float | None) -> Any:
        """Not less sure than this: a proposal that does not say how sure it is is not known to be below it."""
        if not min_confidence:
            return True
        return or_(Proposal.confidence.is_(None), Proposal.confidence >= min_confidence)

    async def ranked(
        self, task_id: uuid.UUID, split: str, *, min_confidence: float | None, descending: bool
    ) -> list[int]:
        """The rows of a split that have an active proposal, by confidence (the ones that do not say it last)."""
        order = Proposal.confidence.desc() if descending else Proposal.confidence.asc()
        result = await self._db.execute(
            select(Proposal.row_index)
            .where(
                Proposal.task_id == task_id,
                Proposal.split == split,
                Proposal.status == ACTIVE,
                self._sure(min_confidence),
            )
            .order_by(order.nulls_last(), Proposal.row_index)
        )
        return list(result.scalars())

    async def left(self, task_id: uuid.UUID, annotator: str, split: str, min_confidence: float | None) -> int:
        """The active proposals of a split that a person has neither decided on nor answered the row of."""
        result = await self._db.execute(
            select(func.count())
            .select_from(Proposal)
            .where(
                Proposal.task_id == task_id,
                Proposal.split == split,
                Proposal.status == ACTIVE,
                self._sure(min_confidence),
                ~exists().where(
                    and_(ProposalDecision.proposal_id == Proposal.id, ProposalDecision.annotator == annotator)
                ),
                ~exists().where(
                    and_(
                        Annotation.task_id == Proposal.task_id,
                        Annotation.annotator == annotator,
                        Annotation.split == Proposal.split,
                        Annotation.row_index == Proposal.row_index,
                    )
                ),
            )
        )
        return int(result.scalar_one())

    async def active_for(
        self, task_id: uuid.UUID, annotator: str, split: str, rows: list[int], min_confidence: float | None = None
    ) -> dict[int, Proposal]:
        """The proposals to show to a person in these rows: the active ones that the person has not decided on (and
        that are not less sure than `min_confidence`)."""
        if not rows:
            return {}
        result = await self._db.execute(
            select(Proposal)
            .where(
                Proposal.task_id == task_id,
                Proposal.split == split,
                Proposal.status == ACTIVE,
                Proposal.row_index.in_(rows),
                self._sure(min_confidence),
            )
            .where(
                ~exists().where(
                    and_(ProposalDecision.proposal_id == Proposal.id, ProposalDecision.annotator == annotator)
                )
            )
        )
        return {p.row_index: p for p in result.scalars()}

    # ---- decisions

    async def decision(self, proposal_id: uuid.UUID, annotator: str) -> ProposalDecision | None:
        result = await self._db.execute(
            select(ProposalDecision).where(
                ProposalDecision.proposal_id == proposal_id, ProposalDecision.annotator == annotator
            )
        )
        return result.scalar_one_or_none()

    def add_decision(self, decision: ProposalDecision) -> None:
        self._db.add(decision)

    async def bands(self, task_id: uuid.UUID, annotator: str | None) -> list[BandCounts]:
        """What was decided, by version of a model and by band of confidence. A decision whose proposal did not say
        how sure it was is in no band."""
        d = ProposalDecision
        band = func.least(func.floor(d.confidence * BANDS), BANDS - 1).label("band")
        query = (
            select(
                d.model,
                d.version,
                band,
                func.count(),
                func.count().filter(d.outcome == "accepted"),
                func.count().filter(d.outcome == "edited"),
                func.count().filter(d.outcome == "rejected"),
            )
            .where(d.task_id == task_id, d.confidence.is_not(None))
            .group_by(d.model, d.version, band)
            .order_by(d.model, d.version, band)
        )
        if annotator is not None:
            query = query.where(d.annotator == annotator)
        return [BandCounts(m, v, int(b), n, a, e, r) for m, v, b, n, a, e, r in (await self._db.execute(query)).all()]

    async def stats(self, task_id: uuid.UUID, annotator: str | None) -> list[ModelCounts]:
        """What was decided, by version of a model. `annotator` keeps only one person's decisions."""
        d = ProposalDecision
        query = (
            select(
                d.model,
                d.version,
                func.count(),
                func.count().filter(d.outcome == "accepted"),
                func.count().filter(d.outcome == "edited"),
                func.count().filter(d.outcome == "rejected"),
                func.avg(d.edit_score).filter(d.outcome == "edited"),
                func.avg(d.decision_ms),
            )
            .where(d.task_id == task_id)
            .group_by(d.model, d.version)
            .order_by(d.model, d.version)
        )
        if annotator is not None:
            query = query.where(d.annotator == annotator)
        return [ModelCounts(*row) for row in (await self._db.execute(query)).all()]
