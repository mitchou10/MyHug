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

# A training job waits for a trainer (`queued`), is being done under a lease (`running`), was stopped by a person
# (`stopped`), or ended: `done` (a model came out of it) or `failed` (and `error` says why).
QUEUED, RUNNING, STOPPED, DONE, FAILED = "queued", "running", "stopped", "done", "failed"
JOB_STATUSES = (QUEUED, RUNNING, STOPPED, DONE, FAILED)
OPEN_JOB_STATUSES = (QUEUED, RUNNING)


class Trainer(Base):
    """A program that trains models (a script, a worker, a job on a GPU machine or a cluster) and **registered
    itself**: who it is, and what it can train. It is known by its owner and its name, like a preannotator, and it
    follows the same rule: whether it is there is not stored, it is worked out from the last sign of life
    (`last_seen_at`). A program that does both registers once in each list, under the same name."""

    __tablename__ = "trainers"
    __table_args__ = (
        UniqueConstraint("owner", "name", name="uq_trainers_name"),
        CheckConstraint("max_jobs >= 1", name="max_jobs"),
        CheckConstraint("max_rows IS NULL OR max_rows >= 1", name="max_rows"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # Whose it is: the sub of the identity provider and the username (lower case), which is in its address.
    owner_id: Mapped[str] = mapped_column(String(255), index=True)
    owner: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    version: Mapped[str] = mapped_column(String(100), default="", server_default="")
    description: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    # What it can train: the kinds of task, the kinds of data (empty: any), the languages it says it handles (empty:
    # not said).
    task_types: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    modalities: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    languages: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # What it runs on, as it says: the platform cannot check it. `kind` is `cpu` or `gpu`; the sizes are optional.
    hardware: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    # How many jobs it takes at once, and the largest dataset it takes, in rows (null: not said).
    max_jobs: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    max_rows: Mapped[int | None] = mapped_column(Integer)
    # The hyperparameters it accepts: the same small schema as the parameters of a preannotator.
    params: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # Private to its owner, or usable by the people who can edit the dataset it is asked to train on.
    shared: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Set when it says it leaves: it is offline until it registers again.
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrainingJob(Base):
    """A training of a model on the answers of a task, given to a trainer. The platform runs nothing: the trainer
    comes to take the job (a **claim**) under a lease that its heartbeats renew; when it stops answering, the job goes
    back to the queue, up to a number of tries. `plan` is what was counted when the job was launched (the rows to train
    on and the rows held out, never their answers); `metrics` and `logs` are **what the trainer says**, kept as it said
    them, never a result of the platform."""

    __tablename__ = "training_jobs"
    __table_args__ = (
        CheckConstraint(f"status IN ({', '.join(repr(s) for s in JOB_STATUSES)})", name="status"),
        CheckConstraint("tries >= 0", name="tries"),
        CheckConstraint("retrain_after IS NULL OR retrain_after >= 1", name="retrain_after"),
        CheckConstraint("progress IS NULL OR (progress >= 0 AND progress <= 1)", name="progress"),
        Index("ix_training_jobs_task_id_created_at", "task_id", "created_at"),
        Index("ix_training_jobs_trainer_id_status", "trainer_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annotation_tasks.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default=QUEUED, server_default=QUEUED)
    # The trainer it was given to. It stays when the trainer is gone, so that the job can be read, but points to
    # nothing.
    trainer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trainers.id", ondelete="SET NULL"))
    trainer: Mapped[str] = mapped_column(String(255))
    trainer_version: Mapped[str] = mapped_column(String(100), default="", server_default="")
    # The hyperparameters, checked against what the trainer accepts, with the defaults of the ones left out.
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    # How the rows are held out (`split` or `fraction` and `seed`) and what was counted (see the service).
    holdout: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    started_by: Mapped[str] = mapped_column(String(255))
    started_by_username: Mapped[str] = mapped_column(String(255))
    # The lease: whoever holds the token works on the job until `lease_until`, which the heartbeats push forward.
    lease_token: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tries: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # What the trainer says of how it goes: a step, its own metrics (declared), a few lines of log.
    step: Mapped[str] = mapped_column(String(200), default="", server_default="")
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    # How far it says it is (0 to 1), and the numbers it reported each time, to draw a curve: `{at, step, metrics}`.
    progress: Mapped[float | None] = mapped_column(Float)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    logs: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    # The files made for the trainer (in the storage), until the job ends.
    data_keys: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))
    error: Mapped[str | None] = mapped_column(String(500))
    # Where the model goes (`owner/name`, chosen when it is launched), the upload of its files, the version it made,
    # and what the trainer said of its run (`seconds`, `hardware`, `energy_kwh`: declared). The score is an evaluation
    # of the model that points back to the job.
    model: Mapped[str] = mapped_column(String(201), default="", server_default="")
    # Set by the person: a new training is proposed once this many rows were answered since this one.
    retrain_after: Mapped[int | None] = mapped_column(Integer)
    upload_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("model_uploads.id", ondelete="SET NULL"))
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"))
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    # The answers of the held-out rows as they were when the job started: kept until the platform has scored.
    truth_key: Mapped[str | None] = mapped_column(String(512))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
