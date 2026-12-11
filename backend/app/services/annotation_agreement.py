"""Agreement between annotators, review of their disagreements and the answer they add up to. All of it is computed
from the answers the server holds (see `agreement`): no number comes from anywhere else. Only the people who can edit
the dataset read it, since it shows what each annotator said."""

import uuid
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field

from app.models import Annotation, AnnotationLabel, AnnotationTask
from app.repositories.annotations import AnnotationRepository
from app.services import agreement
from app.services.actor import Actor
from app.services.agreement import Answer, Consensus, Item
from app.services.annotations import SCALED, AnnotationService, AnswerView
from app.services.dataset_access import EDITORS
from app.services.errors import InvalidTask, NotAllowed

MAX_PAGE = 100
MAX_ANSWERS = 200_000  # the answers of a task read at once


def kind_of(task: AnnotationTask) -> str | None:
    """How the answers of a task are compared, or None for the tasks that cannot be (yet)."""
    if task.type in (
        "classification",
        "row_label",
        "preference",
        "image_classification",
        *(f"{m}_classification" for m in ("audio", "video", "timeseries")),
    ):
        return agreement.MULTI if task.config.get("multiple") else agreement.NOMINAL
    if task.type in SCALED:
        return agreement.INTERVAL
    if task.type in ("ner", "audio_segments", "video_segments", "timeseries_segments"):
        return agreement.REGIONS
    if task.type == "audio_transcription":
        return agreement.TRANSCRIPTION
    if task.type == "text_to_text":
        return agreement.TEXT
    return None


@dataclass(frozen=True)
class Given:
    """An answer and what it says, ready to be compared."""

    annotation: Annotation
    answer: Answer


@dataclass(frozen=True)
class Report:
    measure: str
    value: float | None
    rows_answered: int
    rows_compared: int
    rows_disagreeing: int
    annotators: int
    mean_row_agreement: float | None
    wer: float | None
    threshold: float | None


@dataclass(frozen=True)
class SourceStats:
    """What one source of outputs (a column of a preference) got against the other."""

    name: str
    wins: int
    ties: int
    losses: int


@dataclass(frozen=True)
class PreferenceStats:
    """How a preference was judged: what each source got, and which position the better output was in."""

    answers: int
    rows: int
    sources: list[SourceStats]
    # The better output was the one shown first, or the one shown second (a ranking that follows the position and not
    # the sources would show here), and the answers that said neither.
    first_wins: int
    second_wins: int
    ties: int


@dataclass(frozen=True)
class Reviewed:
    given: Annotation
    view: AnswerView


@dataclass(frozen=True)
class Disagreement:
    split: str
    row_index: int
    agreement: float
    consensus: Consensus
    answers: list[Reviewed] = field(default_factory=list)


@dataclass(frozen=True)
class Disagreements:
    total: int
    items: list[Disagreement]


class AnnotationAgreementService:
    def __init__(self, tasks: AnnotationService, annotations: AnnotationRepository) -> None:
        self._tasks = tasks
        self._annotations = annotations

    async def _editable(self, actor: Actor, task_id: uuid.UUID) -> tuple[AnnotationTask, str]:
        task, _, role = await self._tasks.load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        kind = kind_of(task)
        if kind is None:
            raise InvalidTask("The answers to this kind of task cannot be compared yet")
        return task, kind

    async def answers_of(
        self,
        task: AnnotationTask,
        kind: str,
        keep: Callable[[Annotation], bool] | None = None,
    ) -> dict[tuple[str, int], list[Given]]:
        """The answers given for good to each row, from the oldest. When the text of a row changed, only the answers
        given to the version that most annotators saw are kept (they are the ones that can be compared); `keep` can
        leave other answers out."""
        found = [a for a in await self._annotations.submitted_of(task.id) if keep is None or keep(a)]
        if len(found) > MAX_ANSWERS:
            raise InvalidTask(f"There are more than {MAX_ANSWERS} answers to compare")
        by_row: dict[tuple[str, int], dict[str, list[Annotation]]] = {}
        for a in found:
            by_row.setdefault((a.split, a.row_index), {}).setdefault(a.text_sha256, []).append(a)
        chosen: dict[tuple[str, int], list[Annotation]] = {}
        for key, versions in by_row.items():
            chosen[key] = max(versions.values(), key=lambda group: (len(group), group[-1].created_at))
        ids = [a.id for group in chosen.values() for a in group]
        choices = await self._annotations.choices_of(ids) if kind == agreement.MULTI else {}
        spans = await self._annotations.spans_of(ids) if task.type == "ner" else {}
        captions = await self._annotations.captions_of(ids) if kind == agreement.TEXT else {}
        regions = (
            await self._annotations.regions_of(ids)
            if kind in (agreement.REGIONS, agreement.TRANSCRIPTION) and task.type != "ner"
            else {}
        )
        rows: dict[tuple[str, int], list[Given]] = {}
        for key, group in chosen.items():
            for a in group:
                if kind == agreement.NOMINAL:
                    said = Answer(a.annotator, label=a.label_id)
                elif kind == agreement.MULTI:
                    said = Answer(a.annotator, labels=frozenset(c.label_id for c in choices.get(a.id, [])))
                elif kind == agreement.INTERVAL:
                    said = Answer(a.annotator, value=float(a.value) if a.value is not None else None)
                elif kind == agreement.TEXT:
                    said = Answer(a.annotator, texts=tuple(c.text for c in captions.get(a.id, [])))
                elif task.type == "ner":
                    items = tuple(Item(s.start_char, s.end_char, s.label_id) for s in spans.get(a.id, []))
                    said = Answer(a.annotator, items=items)
                else:
                    items = tuple(
                        Item(float(r.start), float(r.end), ids_[0] if ids_ else None, r.track, r.text)
                        for r, ids_ in regions.get(a.id, [])
                    )
                    said = Answer(a.annotator, items=items)
                rows.setdefault(key, []).append(Given(a, said))
        return rows

    @staticmethod
    def _span(task: AnnotationTask) -> float | None:
        low, high = task.config.get("min"), task.config.get("max")
        return float(high) - float(low) if low is not None and high is not None else None

    @staticmethod
    def _order(labels: list[AnnotationLabel]) -> dict[Hashable, int]:
        return {label.id: i for i, label in enumerate(labels)}

    async def report(self, actor: Actor, task_id: uuid.UUID, threshold: float) -> Report:
        task, kind = await self._editable(actor, task_id)
        labels = await self._annotations.labels(task.id, with_deleted=True)
        rows = await self.answers_of(task, kind)
        answers = [[g.answer for g in given] for given in rows.values()]
        span = self._span(task)
        summary = agreement.summarize(
            kind, answers, threshold=threshold, span=span, universe=[label.id for label in labels]
        )
        order = self._order(labels)
        judged = [agreement.judge(kind, r, threshold=threshold, span=span, order=order).agreement for r in answers]
        people = {g.annotation.annotator for given in rows.values() for g in given}
        regional = kind in (agreement.REGIONS, agreement.TRANSCRIPTION)
        return Report(
            measure=summary.measure,
            value=summary.value,
            rows_answered=len(rows),
            rows_compared=summary.rows,
            rows_disagreeing=sum(1 for j in judged if j is not None and j < 1),
            annotators=len(people),
            mean_row_agreement=summary.mean_row_agreement,
            wer=summary.wer,
            threshold=threshold if regional else None,
        )

    async def preference_stats(self, actor: Actor, task_id: uuid.UUID) -> PreferenceStats:
        """The answers to a preference counted: for each of the two sources its wins, ties and losses, from the answers
        submitted for the outputs as they are now. Only the people who can edit the dataset."""
        task, kind = await self._editable(actor, task_id)
        if task.type != "preference":
            raise InvalidTask("Only a preference has wins and losses")
        names = {label.id: label.name for label in await self._annotations.labels(task.id, with_deleted=True)}
        first, second = task.config.get("output_columns") or ["A", "B"]
        wins = {"A": 0, "B": 0}
        ties = 0
        first_wins = second_wins = 0
        rows = await self.answers_of(task, kind)
        for given in rows.values():
            for g in given:
                better = names.get(g.annotation.label_id) if g.annotation.label_id else None
                if better == "tie":
                    ties += 1
                elif better in wins:
                    wins[better] += 1
                    if g.annotation.shown_first == better:
                        first_wins += 1
                    elif g.annotation.shown_first is not None:
                        second_wins += 1
        sources = [
            SourceStats(first, wins["A"], ties, wins["B"]),
            SourceStats(second, wins["B"], ties, wins["A"]),
        ]
        # The better source first: a tie counts for half a win, as in the usual win rate.
        sources.sort(key=lambda x: -((x.wins + x.ties / 2) / ((x.wins + x.ties + x.losses) or 1)))
        return PreferenceStats(
            answers=wins["A"] + wins["B"] + ties,
            rows=len(rows),
            sources=sources,
            first_wins=first_wins,
            second_wins=second_wins,
            ties=ties,
        )

    async def disagreements(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        *,
        threshold: float,
        split: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Disagreements:
        """The rows where the annotators do not all say the same, the most divided first. Each one comes with what the
        annotators said and what it adds up to."""
        task, kind = await self._editable(actor, task_id)
        labels = await self._annotations.labels(task.id, with_deleted=True)
        order, span = self._order(labels), self._span(task)
        rows = await self.answers_of(task, kind, (lambda a: a.split == split) if split else None)
        divided = []
        for (row_split, row_index), given in rows.items():
            done = agreement.judge(kind, [g.answer for g in given], threshold=threshold, span=span, order=order)
            if done.agreement is not None and done.agreement < 1:
                divided.append((done.agreement, row_split, row_index, done.consensus, given))
        divided.sort(key=lambda d: (d[0], d[1], d[2]))
        page = divided[offset : offset + min(limit, MAX_PAGE)]
        flat = [g.annotation for *_, given in page for g in given]
        views = iter(await self._tasks.views_of(flat))
        items = [
            Disagreement(
                row_split,
                row_index,
                score,
                consensus,
                [Reviewed(g.annotation, next(views)) for g in given],
            )
            for score, row_split, row_index, consensus, given in page
        ]
        return Disagreements(len(divided), items)
