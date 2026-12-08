import uuid
from dataclasses import dataclass, field

from app.models import ColumnAnnotation, DatasetColumn, Proposal
from app.models.annotation import OPEN, VALUE_TYPES
from app.repositories.annotations import AnnotationRepository
from app.repositories.dataset_versions import DatasetVersionRepository
from app.services import proposal_diff
from app.services.actor import Actor
from app.services.annotations import (
    ANNOTATORS,
    COLUMN_SPLIT,
    MAX_FORMATS,
    MAX_TEXT,
    AnnotationService,
    AnswerBody,
    ColumnInput,
)
from app.services.dataset_access import EDITORS
from app.services.errors import InvalidTask, LabelNotFound, NotAllowed, TaskClosed, VersionNotFound

# What a proposal can differ on: the fields of a column that an annotator describes.
FIELDS = ("role_label_id", "value_type", "formats", "unit", "description")


@dataclass(frozen=True)
class ColumnBody:
    """What a person says of a column. A role is one of the labels of the task."""

    role_label_id: uuid.UUID | None = None
    value_type: str = "text"
    formats: tuple[str, ...] = ()
    unit: str | None = None
    description: str = ""


@dataclass(frozen=True)
class ColumnSummary:
    """A column of the dataset as it is now, what each annotator proposed for it, and where they differ."""

    column: DatasetColumn
    proposals: list[ColumnAnnotation]
    disagreements: list[str] = field(default_factory=list)


class ColumnAnnotationService:
    """The description of the columns of a table by its annotators (a `column_schema` task).

    Nothing here is answered row by row. Each person describes each column once; the people who can edit the dataset
    see all the proposals, and one of them can be applied: it is the only way for an annotation to change the schema of
    reference of a dataset."""

    def __init__(
        self, tasks: AnnotationService, annotations: AnnotationRepository, versions: DatasetVersionRepository
    ) -> None:
        self._tasks = tasks
        self._annotations = annotations
        self._versions = versions

    async def _load(self, actor: Actor, task_id: uuid.UUID):  # noqa: ANN202
        task, dataset, role = await self._tasks.load(actor, task_id)
        if task.type != "column_schema":
            raise InvalidTask("Only a task that describes the columns has columns to describe")
        return task, dataset, role

    async def _columns(self, dataset_id: uuid.UUID) -> dict[str, DatasetColumn]:
        version = await self._versions.latest(dataset_id)
        if version is None:
            raise VersionNotFound
        return {c.name: c for c in await self._versions.columns(version.id)}

    async def mine(self, actor: Actor, task_id: uuid.UUID) -> list[ColumnAnnotation]:
        task, _, _ = await self._load(actor, task_id)
        return await self._annotations.column_annotations(task.id, annotator=actor.user_id)

    async def suggestions(self, actor: Actor, task_id: uuid.UUID) -> list[Proposal]:
        """What models proposed for the columns, for the people who can describe them and have not decided yet."""
        task, dataset, role = await self._load(actor, task_id)
        if role not in ANNOTATORS:
            raise NotAllowed
        names = list(await self._columns(dataset.id))
        found = await self._tasks.active_proposals(actor, task, COLUMN_SPLIT, list(range(len(names))))
        mine = {c.column_name for c in await self._annotations.column_annotations(task.id, annotator=actor.user_id)}
        return [p for i, p in sorted(found.items()) if names[i] not in mine]

    async def put(
        self,
        actor: Actor,
        task_id: uuid.UUID,
        column: str,
        body: ColumnBody,
        *,
        proposal_id: uuid.UUID | None = None,
        decision_ms: int | None = None,
    ) -> ColumnAnnotation:
        """My description of a column: made, or replaced (sending the same thing twice changes nothing).

        `proposal_id` says "this is about that proposal of a model": the server compares the two, and records whether
        the proposal was kept or corrected (once)."""
        task, dataset, role = await self._load(actor, task_id)
        if role not in ANNOTATORS:
            raise NotAllowed
        if task.status != OPEN:
            raise TaskClosed
        names = list(await self._columns(dataset.id))
        if column not in names:
            raise InvalidTask(f"The dataset has no column {column!r}")
        labels = {label.id: label for label in await self._annotations.labels(task.id)}
        if body.role_label_id is not None and body.role_label_id not in labels:
            raise LabelNotFound
        if body.value_type not in VALUE_TYPES:
            raise InvalidTask(f"The type of a value is one of: {', '.join(VALUE_TYPES)}")
        formats = [f for f in dict.fromkeys(" ".join(f.split()) for f in body.formats) if f]
        if len(formats) > MAX_FORMATS or any(len(f) > MAX_TEXT for f in formats):
            raise InvalidTask(f"A column has at most {MAX_FORMATS} formats, of {MAX_TEXT} characters at most")
        unit = " ".join((body.unit or "").split()) or None
        if unit and len(unit) > 50:
            raise InvalidTask("A unit has at most 50 characters")
        proposal = None
        given: dict = {}
        if proposal_id is not None:
            proposal = await self._tasks.proposal_for(actor, task, COLUMN_SPLIT, names.index(column), proposal_id)
            given = proposal_diff.payload_of(
                AnswerBody(
                    column=ColumnInput(
                        column, body.role_label_id, body.value_type, tuple(formats), unit, body.description
                    )
                )
            )
        saved = await self._annotations.put_column(
            {
                "task_id": task.id,
                "annotator": actor.user_id,
                "annotator_username": actor.username,
                "column_name": column,
                "role_label_id": body.role_label_id,
                "value_type": body.value_type,
                "formats": formats,
                "unit": unit,
                "description": body.description.strip(),
            }
        )
        if proposal is not None:
            await self._tasks.record_decision(actor, task, dataset, proposal, given, decision_ms)
        await self._annotations.commit()
        return saved

    async def take_back(self, actor: Actor, task_id: uuid.UUID, column: str) -> None:
        task, _, role = await self._load(actor, task_id)
        if role not in ANNOTATORS:
            raise NotAllowed
        if task.status != OPEN:
            raise TaskClosed
        await self._annotations.remove_column(task.id, actor.user_id, column)
        await self._annotations.commit()

    async def summary(self, actor: Actor, task_id: uuid.UUID) -> list[ColumnSummary]:
        """Column by column, what everybody proposed and where they disagree. For the people who can edit."""
        task, dataset, role = await self._load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        columns = await self._columns(dataset.id)
        by_column: dict[str, list[ColumnAnnotation]] = {}
        for proposal in await self._annotations.column_annotations(task.id):
            by_column.setdefault(proposal.column_name, []).append(proposal)
        out = []
        for name, column in columns.items():
            proposals = by_column.get(name, [])
            differ = [
                f
                for f in FIELDS
                if len({repr(getattr(p, f)) for p in proposals}) > 1  # the same answer from two people is not a dispute
            ]
            out.append(ColumnSummary(column, proposals, differ))
        return out

    async def apply(self, actor: Actor, task_id: uuid.UUID, column: str, annotator: str) -> DatasetColumn:
        """Takes the proposal of one person as the description of the column in the schema of the dataset."""
        task, dataset, role = await self._load(actor, task_id)
        if role not in EDITORS:
            raise NotAllowed
        target = (await self._columns(dataset.id)).get(column)
        if target is None:
            raise InvalidTask(f"The dataset has no column {column!r}")
        chosen = next(
            (
                p
                for p in await self._annotations.column_annotations(task.id, annotator=annotator)
                if p.column_name == column
            ),
            None,
        )
        if chosen is None:
            raise InvalidTask("This person did not describe this column")
        labels = {label.id: label for label in await self._annotations.labels(task.id, with_deleted=True)}
        target.value_type = chosen.value_type
        target.formats = list(chosen.formats)
        target.unit = chosen.unit
        target.description = chosen.description
        role_label = labels.get(chosen.role_label_id) if chosen.role_label_id else None
        target.role = role_label.name if role_label else None
        await self._annotations.commit()
        return target
