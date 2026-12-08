import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# A run takes proposals while it is `running`; `stopped` and `done` do not, and a `deleted` one is only a memory. A run
# given to a preannotator is `queued` until it takes its first batch, and `failed` when nobody could do it.
QUEUED, RUNNING, STOPPED, DONE, FAILED, DELETED = "queued", "running", "stopped", "done", "failed", "deleted"
RUN_STATUSES = (QUEUED, RUNNING, STOPPED, DONE, FAILED, DELETED)
# What a row of a run given to a preannotator is: to do, taken (under a lease that ends), done, or failed.
TODO, LEASED, ITEM_DONE, ITEM_FAILED = "todo", "leased", "done", "failed"
ITEM_STATUSES = (TODO, LEASED, ITEM_DONE, ITEM_FAILED)
# A proposal is `active` until another run proposes the same row (`superseded`). Deleting a run deletes its proposals.
ACTIVE, SUPERSEDED = "active", "superseded"
PROPOSAL_STATUSES = (ACTIVE, SUPERSEDED)
ACCEPTED, EDITED, REJECTED = "accepted", "edited", "rejected"
OUTCOMES = (ACCEPTED, EDITED, REJECTED)
# Where an answer comes from: written by a person, or made from a proposal (as it was, or corrected).
ORIGIN_HUMAN, ORIGIN_ACCEPTED, ORIGIN_EDITED = "human", "model_accepted", "model_edited"
ORIGINS = (ORIGIN_HUMAN, ORIGIN_ACCEPTED, ORIGIN_EDITED)


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(repr(v) for v in values)


class Preannotator(Base):
    """A program that makes proposals (a worker, a script, a service) and **registered itself**: who it is, and what it
    can do. It is known by its owner and its name. Whether it is there is not stored: it is worked out from the last
    sign of life (`last_seen_at`), so a program that stops is offline a little later, without anybody saying so."""

    __tablename__ = "preannotators"
    __table_args__ = (
        UniqueConstraint("owner", "name", name="uq_preannotators_name"),
        CheckConstraint("max_batch >= 1", name="max_batch"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Whose it is: the sub of the identity provider and the username (lower case), which is in its address.
    owner_id: Mapped[str] = mapped_column(String(255), index=True)
    owner: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[str] = mapped_column(String(100), default="", server_default="")
    description: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    # What it can do: the kinds of task it answers, the kinds of data it reads (empty: any), the languages it says it
    # speaks (empty: not said), the largest batch it takes, and the parameters it accepts (a small schema).
    task_types: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    modalities: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    languages: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    max_batch: Mapped[int] = mapped_column(Integer, default=100, server_default="100")
    params: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # Private to its owner, or usable by the people who can edit the dataset it is asked to work on.
    shared: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # It also answers interactively: one image and one prompt (clicks, a box), in a few seconds.
    interactive: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Set when it says it leaves: it is offline until it registers again.
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# A call waits for a preannotator (`pending`), is taken by it (`taken`), and ends `done`, `failed` (it said so) or
# `expired` (nobody answered before the deadline).
CALL_PENDING, CALL_TAKEN, CALL_DONE, CALL_FAILED, CALL_EXPIRED = "pending", "taken", "done", "failed", "expired"
CALL_STATUSES = (CALL_PENDING, CALL_TAKEN, CALL_DONE, CALL_FAILED, CALL_EXPIRED)


class InteractiveCall(Base):
    """A question put to a preannotator while a person waits: one image of a task and a prompt (points, a box), and
    what it answered (a polygon). It is kept only to pass the call and the answer through, and to limit the calls of a
    person: it is not a proposal, and nothing counts until the person validates what they make of it."""

    __tablename__ = "interactive_calls"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in(CALL_STATUSES)})", name="status"),
        Index("ix_interactive_calls_waiting", "preannotator_id", "status"),
        Index("ix_interactive_calls_person", "requested_by", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("annotation_tasks.id", ondelete="CASCADE"))
    preannotator_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("preannotators.id", ondelete="CASCADE"))
    split: Mapped[str] = mapped_column(String(50))
    row_index: Mapped[int] = mapped_column(Integer)
    requested_by: Mapped[str] = mapped_column(String(255))
    prompt: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(10), default=CALL_PENDING, server_default=CALL_PENDING)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PreannotationRun(Base):
    """A batch of proposals that a model made for the rows of a task. The platform runs no model: whoever runs one
    (a script, a notebook) opens a run, sends what it predicted in batches, and closes it. `model` and `version` say
    which model, so that what people did with the proposals can be told by version."""

    __tablename__ = "preannotation_runs"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in(RUN_STATUSES)})", name="status"),
        CheckConstraint("expected IS NULL OR expected >= 0", name="expected"),
        Index("ix_preannotation_runs_task_id_created_at", "task_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_tasks.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default=RUNNING, server_default=RUNNING)
    model: Mapped[str] = mapped_column(String(255))
    version: Mapped[str] = mapped_column(String(100), default="", server_default="")
    # How many proposals the sender plans to make, if it says: only to show how far the run is.
    expected: Mapped[int | None] = mapped_column(Integer)
    # What the sender says of how it ran the model (a threshold, a prompt...): kept, never read by the server.
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    started_by: Mapped[str] = mapped_column(String(255))
    started_by_username: Mapped[str] = mapped_column(String(255))
    # Given to a preannotator, which takes the rows by batches (they are in `preannotation_items`). It stays when the
    # preannotator is gone, so that the run can be read, but points to nothing.
    preannotator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("preannotators.id", ondelete="SET NULL"))
    # How the rows were chosen (`unannotated`, `all`, `sample`) and why a run failed.
    selection: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PreannotationItem(Base):
    """A row that a run given to a preannotator has to do. Chosen once, when the run starts. A preannotator takes some
    under a lease (`lease_token`, until `lease_until`): if it does not answer in time, they go back to be taken again,
    up to a number of tries."""

    __tablename__ = "preannotation_items"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in(ITEM_STATUSES)})", name="status"),
        CheckConstraint("row_index >= 0", name="row_index"),
        UniqueConstraint("run_id", "split", "row_index", name="uq_preannotation_items_row"),
        Index("ix_preannotation_items_run_id_status", "run_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("preannotation_runs.id", ondelete="CASCADE"))
    split: Mapped[str] = mapped_column(String(50))
    row_index: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default=TODO, server_default=TODO)
    tries: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    lease_token: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(500))


class Proposal(Base):
    """What a model says of one row. It is **never an answer**: it is not counted, not exported, not compared, until a
    person validates it. `payload` has the shape of an answer to the task (a label, passages, pairs, a number, cells).
    One proposal per row and run, and one active proposal per row of a task."""

    __tablename__ = "proposals"
    __table_args__ = (
        CheckConstraint(f"status IN ({_in(PROPOSAL_STATUSES)})", name="status"),
        CheckConstraint("row_index >= 0", name="row_index"),
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="confidence"),
        UniqueConstraint("run_id", "split", "row_index", name="uq_proposals_run_row"),
        Index(
            "uq_proposals_active_row",
            "task_id",
            "split",
            "row_index",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("preannotation_runs.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_tasks.id", ondelete="CASCADE"))
    split: Mapped[str] = mapped_column(String(50))
    row_index: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default=ACTIVE, server_default=ACTIVE)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # What the model thinks of its own proposal, from 0 to 1.
    confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProposalDecision(Base):
    """What a person did with a proposal: accepted as it was, corrected, or rejected. **Immutable**: the server
    makes it, from the proposal and the answer, and nothing changes it afterwards. It holds numbers and names, never
    the content that was annotated, and it has no key that blocks the deletion of a proposal, a task or a dataset:
    the statistics of a model outlive them."""

    __tablename__ = "proposal_decisions"
    __table_args__ = (
        CheckConstraint(f"outcome IN ({_in(OUTCOMES)})", name="outcome"),
        CheckConstraint("edit_score IS NULL OR (edit_score >= 0 AND edit_score <= 1)", name="edit_score"),
        UniqueConstraint("proposal_id", "annotator", name="uq_proposal_decisions_annotator"),
        Index("ix_proposal_decisions_task_id", "task_id"),
        Index("ix_proposal_decisions_model", "model", "version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # No foreign keys: see above. `proposal_id` is only the memory of the proposal.
    proposal_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    run_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    annotator: Mapped[str] = mapped_column(String(255))
    outcome: Mapped[str] = mapped_column(String(10))
    model: Mapped[str] = mapped_column(String(255))
    version: Mapped[str] = mapped_column(String(100), default="", server_default="")
    task_type: Mapped[str] = mapped_column(String(30))
    # What the data is (`text`, `table`...) and its language, to tell a model's results by kind of data.
    modality: Mapped[str] = mapped_column(String(20))
    language: Mapped[str] = mapped_column(String(50), default="", server_default="")
    confidence: Mapped[float | None] = mapped_column(Float)
    # How much of the proposal was redone, from 0 (nothing) to 1 (everything). Null for a rejection.
    edit_score: Mapped[float | None] = mapped_column(Float)
    # How long the person took on the row, if the screen said.
    decision_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
