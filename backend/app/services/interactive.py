"""Interactive proposals: a person clicks an object (or draws a box around it) and a preannotator that is there gives
the polygon, in a few seconds. It is not a batch and not a proposal: the platform only passes the call and the answer
through, and the polygon becomes a draft of the person, who corrects it and validates it like a shape they drew.
Nothing is counted for a model, since nothing was proposed.

The preannotators come to the platform, so a call waits in the database until one takes it (`claim`) and answers
(`answer`); the person's request waits for that, under a short deadline."""

import asyncio
import math
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import settings
from app.models import AnnotationLabel, AnnotationTask, InteractiveCall, Preannotator
from app.models.annotation import OPEN
from app.models.preannotation import CALL_DONE, CALL_EXPIRED, CALL_FAILED, CALL_TAKEN
from app.repositories.annotations import AnnotationRepository
from app.repositories.interactive import InteractiveRepository
from app.repositories.preannotators import PreannotatorRepository
from app.services.actor import Actor
from app.services.annotations import ANNOTATORS, AnnotationService, ObjectInput
from app.services.errors import (
    CallNotFound,
    InteractiveFailed,
    InteractiveLimitReached,
    InteractiveTimeout,
    InvalidRun,
    InvalidTask,
    LabelNotFound,
    NoInteractivePreannotator,
    NotAllowed,
    PreannotatorLeft,
    RowNotFound,
    TaskClosed,
)
from app.services.image_files import SignedImage
from app.services.preannotators import INTERACTIVE, PreannotatorService, is_online

MAX_CLICKS = 20
POLL_SECONDS = 0.1


@dataclass(frozen=True)
class Click:
    x: float
    y: float
    positive: bool = True


@dataclass(frozen=True)
class Prompt:
    """What the person points at, as fractions of the image: clicks (on the object, or off it) and/or a box."""

    clicks: list[Click]
    box: tuple[float, float, float, float] | None = None
    label_id: uuid.UUID | None = None

    def body(self) -> dict[str, Any]:
        return {
            "points": [{"x": c.x, "y": c.y, "positive": c.positive} for c in self.clicks],
            "box": list(self.box) if self.box else None,
            "label_id": str(self.label_id) if self.label_id else None,
        }


@dataclass(frozen=True)
class Availability:
    available: bool
    preannotator: str | None = None


@dataclass(frozen=True)
class Suggestion:
    points: list[tuple[float, float]]
    label_id: uuid.UUID | None
    preannotator: str


@dataclass(frozen=True)
class ClaimedCall:
    id: uuid.UUID
    expires_at: datetime
    task: AnnotationTask
    labels: list[AnnotationLabel]
    image: SignedImage
    prompt: dict[str, Any]


def _fraction(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= 1


class InteractiveService:
    def __init__(
        self,
        annotations: AnnotationService,
        answers: AnnotationRepository,
        calls: InteractiveRepository,
        preannotators: PreannotatorService,
        registry: PreannotatorRepository,
    ) -> None:
        self._annotations = annotations
        self._answers = answers
        self._calls = calls
        self._preannotators = preannotators
        self._registry = registry

    # ---- the person

    async def _candidates(self, actor: Actor, task: AnnotationTask, dataset: Any) -> list[Preannotator]:
        """The preannotators that are there, answer interactively this kind of task, are the person's or shared, and
        may read the data of the dataset (its owner's, or the owner of the dataset allows others')."""
        found = await self._registry.usable_by(actor.user_id, with_shared=True)
        return [
            p
            for p in found
            if p.interactive
            and p.left_at is None
            and is_online(p)
            and task.type in p.task_types
            and (not p.modalities or dataset.modality in p.modalities)
            and (p.owner == dataset.owner.lower() or dataset.allow_external_preannotators)
        ]

    async def _task(self, actor: Actor, task_id: uuid.UUID) -> tuple[AnnotationTask, Any]:
        task, dataset, role = await self._annotations.load(actor, task_id)
        if role not in ANNOTATORS:
            raise NotAllowed
        if task.type not in INTERACTIVE:
            raise InvalidRun("Only a task of boxes or of outlines is outlined from a click")
        return task, dataset

    async def availability(self, actor: Actor, task_id: uuid.UUID) -> Availability:
        """Whether a preannotator could outline from a click now: the screen shows its tool only then."""
        try:
            task, dataset = await self._task(actor, task_id)
        except InvalidRun:
            return Availability(False)
        found = await self._candidates(actor, task, dataset)
        return Availability(bool(found), f"{found[0].owner}/{found[0].name}" if found else None)

    @staticmethod
    def _checked(prompt: Prompt, labels: dict[uuid.UUID, AnnotationLabel]) -> None:
        if not prompt.clicks and prompt.box is None:
            raise InvalidRun("Point at the object: a click, or a box")
        if len(prompt.clicks) > MAX_CLICKS:
            raise InvalidRun(f"At most {MAX_CLICKS} clicks")
        if any(not (_fraction(c.x) and _fraction(c.y)) for c in prompt.clicks):
            raise InvalidRun("A click is a fraction of the image, between 0 and 1")
        if prompt.box is not None:
            x1, y1, x2, y2 = prompt.box
            if not all(_fraction(v) for v in prompt.box) or x2 <= x1 or y2 <= y1:
                raise InvalidRun(
                    "A box is (x1, y1, x2, y2), fractions of the image, the first corner before the second"
                )
        if prompt.label_id is not None and prompt.label_id not in labels:
            raise LabelNotFound

    async def suggest(self, actor: Actor, task_id: uuid.UUID, split: str, row_index: int, prompt: Prompt) -> Suggestion:
        """The polygon a preannotator gives for what the person points at. Refused when nobody is there to do it, when
        the person made too many calls this minute; fails when it does not answer before the deadline."""
        task, dataset = await self._task(actor, task_id)
        if task.status != OPEN:
            raise TaskClosed
        labels = {label.id: label for label in await self._answers.labels(task.id)}
        self._checked(prompt, labels)
        counts = await self._annotations.row_counts(task, dataset)
        if not 0 <= row_index < counts.get(split, 0):
            raise RowNotFound
        found = await self._candidates(actor, task, dataset)
        if not found:
            raise NoInteractivePreannotator
        now = await self._calls.now()
        if (
            await self._calls.calls_since(actor.user_id, now - timedelta(minutes=1))
            >= settings.INTERACTIVE_CALLS_PER_MINUTE
        ):
            raise InteractiveLimitReached
        chosen = found[0]
        call = InteractiveCall(
            task_id=task.id,
            preannotator_id=chosen.id,
            split=split,
            row_index=row_index,
            requested_by=actor.user_id,
            prompt=prompt.body(),
            expires_at=now + timedelta(seconds=settings.INTERACTIVE_DEADLINE_SECONDS),
        )
        self._calls.add(call)
        await self._calls.commit()
        deadline = datetime.now(UTC) + timedelta(seconds=settings.INTERACTIVE_DEADLINE_SECONDS)
        while True:
            await self._calls.reload(call)
            if call.status in (CALL_DONE, CALL_FAILED):
                break
            if datetime.now(UTC) >= deadline:
                call.status = CALL_EXPIRED
                await self._calls.commit()
                raise InteractiveTimeout
            await self._calls.commit()  # ends the transaction: what the preannotator writes is read at the next turn
            await asyncio.sleep(POLL_SECONDS)
        await self._calls.commit()
        who = f"{chosen.owner}/{chosen.name}"
        if call.status == CALL_FAILED:
            raise InteractiveFailed(f"{who}: {call.error or 'it could not outline it'}")
        return self._polygon(task, labels, prompt, call.result or {}, who)

    @staticmethod
    def _polygon(
        task: AnnotationTask, labels: dict[uuid.UUID, AnnotationLabel], prompt: Prompt, result: dict[str, Any], who: str
    ) -> Suggestion:
        """What it gave, checked as a shape of the task is (inside the image, 3 points at least, not too many)."""
        raw = result.get("points")
        try:
            points = [(float(x), float(y)) for x, y in raw or []]
            label = prompt.label_id or next(iter(labels))
            AnnotationService._objects(task, [ObjectInput(label, points)], labels)  # noqa: SLF001
        except (InvalidTask, LabelNotFound, TypeError, ValueError, StopIteration) as error:
            raise InteractiveFailed(f"{who} gave a shape that is not valid: {error}") from error
        return Suggestion(points, prompt.label_id, who)

    # ---- the preannotator

    async def claim(self, actor: Actor, owner: str, name: str) -> ClaimedCall | None:
        """The next call for a preannotator, waiting a few seconds for one: None when there is none. Asking is a sign
        of life."""
        found = await self._preannotators.own(actor, owner, name)
        if found.left_at is not None:
            raise PreannotatorLeft
        stop = datetime.now(UTC) + timedelta(seconds=settings.INTERACTIVE_WAIT_SECONDS)
        while True:
            await self._registry.touch(found)
            call = await self._calls.take_next(found.id)
            await self._calls.commit()
            if call is not None:
                made = await self._read(call)
                if made is not None:
                    return made
            if datetime.now(UTC) >= stop:
                return None
            await asyncio.sleep(POLL_SECONDS * 2)

    async def _read(self, call: InteractiveCall) -> ClaimedCall | None:
        """The call with the image, read as the person who asked may read it. An image that is gone fails the call."""
        person = Actor(user_id=call.requested_by, username="")
        try:
            task, dataset, _ = await self._annotations.load(person, call.task_id)
            images = await self._annotations.signed_images(
                task, dataset, call.split, call.row_index, 1, settings.INTERACTIVE_IMAGE_SECONDS
            )
        except Exception as error:  # noqa: BLE001 - whatever it is, the person waits for an answer
            call.status, call.error = CALL_FAILED, str(error)[:500]
            await self._calls.commit()
            return None
        if not images:
            call.status, call.error = CALL_FAILED, "The image is gone"
            await self._calls.commit()
            return None
        return ClaimedCall(
            call.id, call.expires_at, task, await self._answers.labels(task.id), images[0], dict(call.prompt)
        )

    async def answer(
        self,
        actor: Actor,
        owner: str,
        name: str,
        call_id: uuid.UUID,
        points: list[tuple[float, float]] | None,
        error: str | None,
    ) -> None:
        """What a preannotator made of a call it took: a polygon, or why it could not. Answering twice, or after the
        person stopped waiting, is refused."""
        found = await self._preannotators.own(actor, owner, name)
        await self._registry.touch(found)
        call = await self._calls.get(call_id)
        if call is None or call.preannotator_id != found.id or call.status != CALL_TAKEN:
            raise CallNotFound
        if (points is None) == (error is None):
            raise InvalidRun("An answer is a polygon, or the reason why there is none")
        if points is not None:
            call.status, call.result = CALL_DONE, {"points": [[x, y] for x, y in points]}
        else:
            call.status, call.error = CALL_FAILED, (error or "")[:500]
        await self._calls.commit()
