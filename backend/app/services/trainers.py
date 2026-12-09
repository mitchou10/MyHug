"""The trainers: programs that train models and say, by themselves, that they are there and what they can train. They
follow the same rules as the preannotators (see `registry`): they register (the same call twice changes nothing), say
from time to time that they are still there, and leave. Whether one is online is worked out from its last sign of life.

One table for each, over a shared base (`registry`) and not one table with a `kind`: what a trainer says of itself
(hardware, jobs at once, rows) and what a preannotator says (batch, interactive) have little in common, each is
checked, listed and left on its own, and the runs of the preannotators hold keys to their table. What a program that
does both gains from one table is only to register once, and the SDK does that for it."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.config import settings
from app.models import Trainer
from app.models.dataset import MODALITIES
from app.repositories.trainers import TrainerRepository
from app.services.actor import Actor
from app.services.annotations import IMPLEMENTED
from app.services.dataset_access import DatasetAccess
from app.services.errors import InvalidTrainer, NotAllowed, TooManyTrainers, TrainerLeft, TrainerNotFound
from app.services.registry import MAX_LANGUAGES, MAX_PARAMS, NAME, ParamInput, check_param, is_alive

HARDWARE_KINDS = ("cpu", "gpu")
MAX_ROWS = 2_000_000_000


@dataclass(frozen=True)
class HardwareInput:
    """What a trainer says it runs on. The platform cannot check it."""

    kind: str = "cpu"
    memory_gb: float | None = None
    gpus: int = 0
    gpu_memory_gb: float | None = None


@dataclass(frozen=True)
class TrainerInput:
    version: str = ""
    description: str = ""
    task_types: list[str] = field(default_factory=list)
    modalities: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    hardware: HardwareInput = field(default_factory=HardwareInput)
    max_jobs: int = 1
    max_rows: int | None = None
    params: list[ParamInput] = field(default_factory=list)
    shared: bool = False


@dataclass(frozen=True)
class TrainerView:
    trainer: Trainer
    online: bool


def is_online(t: Trainer) -> bool:
    return is_alive(t.last_seen_at, t.left_at, datetime.now(UTC), settings.TRAINER_ONLINE_AFTER_SECONDS)


def _hardware(item: HardwareInput) -> dict[str, Any]:
    if item.kind not in HARDWARE_KINDS:
        raise InvalidTrainer(f"The hardware is one of {', '.join(HARDWARE_KINDS)}")
    for size in (item.memory_gb, item.gpu_memory_gb):
        if size is not None and not 0 < size <= 1_000_000:
            raise InvalidTrainer("A memory is a positive number of gigabytes")
    if item.gpus < 0 or item.gpus > 1024:
        raise InvalidTrainer("A trainer has from 0 to 1024 cards")
    if item.kind == "cpu" and (item.gpus or item.gpu_memory_gb is not None):
        raise InvalidTrainer("A trainer on cpu has no card: say gpu")
    if item.kind == "gpu" and item.gpus < 1:
        raise InvalidTrainer("A trainer on gpu has at least one card")
    return {
        "kind": item.kind,
        "memory_gb": item.memory_gb,
        "gpus": item.gpus,
        "gpu_memory_gb": item.gpu_memory_gb,
    }


class TrainerService:
    def __init__(self, trainers: TrainerRepository, access: DatasetAccess) -> None:
        self._trainers = trainers
        self._access = access

    @staticmethod
    def _checked(name: str, data: TrainerInput) -> dict[str, Any]:
        if not NAME.match(name):
            raise InvalidTrainer("A name is lower case letters, digits, . _ and -, from 1 to 100 characters")
        if len(data.version) > 100 or len(data.description) > 1000:
            raise InvalidTrainer("A version has at most 100 characters, a description 1000")
        types = list(dict.fromkeys(data.task_types))
        if not types:
            raise InvalidTrainer("A trainer trains at least one kind of task")
        unknown = [t for t in types if t not in IMPLEMENTED]
        if unknown:
            raise InvalidTrainer(f"Unknown kind of task: {', '.join(unknown)}. Known: {', '.join(IMPLEMENTED)}")
        modalities = list(dict.fromkeys(data.modalities))
        if any(m not in MODALITIES for m in modalities):
            raise InvalidTrainer(f"The kinds of data are among {', '.join(MODALITIES)}")
        languages = list(dict.fromkeys(lang.strip().lower() for lang in data.languages if lang.strip()))
        if len(languages) > MAX_LANGUAGES or any(len(lang) > 20 for lang in languages):
            raise InvalidTrainer(f"At most {MAX_LANGUAGES} languages of at most 20 characters")
        if not 1 <= data.max_jobs <= settings.TRAINER_MAX_JOBS:
            raise InvalidTrainer(f"A trainer takes from 1 to {settings.TRAINER_MAX_JOBS} jobs at once")
        if data.max_rows is not None and not 1 <= data.max_rows <= MAX_ROWS:
            raise InvalidTrainer(f"The largest dataset is from 1 to {MAX_ROWS} rows")
        if len(data.params) > MAX_PARAMS:
            raise InvalidTrainer(f"At most {MAX_PARAMS} hyperparameters")
        params = [check_param(p, InvalidTrainer) for p in data.params]
        if len({p["name"] for p in params}) != len(params):
            raise InvalidTrainer("Two hyperparameters have the same name")
        return {
            "version": data.version.strip(),
            "description": data.description.strip(),
            "task_types": types,
            "modalities": modalities,
            "languages": languages,
            "hardware": _hardware(data.hardware),
            "max_jobs": data.max_jobs,
            "max_rows": data.max_rows,
            "params": params,
            "shared": data.shared,
        }

    @staticmethod
    def _own(actor: Actor, owner: str) -> None:
        if owner.lower() != actor.username.lower():
            raise NotAllowed

    async def own(self, actor: Actor, owner: str, name: str) -> Trainer:
        """One of the actor's own, or TrainerNotFound (for someone else's it looks like it does not exist)."""
        found = await self._trainers.get(owner.lower(), name)
        if found is None or found.owner_id != actor.user_id:
            raise TrainerNotFound
        return found

    async def usable(self, actor: Actor, owner: str, name: str) -> Trainer:
        """A trainer the actor may give work to: their own, or one that is shared. For anybody else it does not
        exist."""
        found = await self._trainers.get(owner.lower(), name)
        if found is None or (found.owner_id != actor.user_id and not found.shared):
            raise TrainerNotFound
        return found

    async def touch(self, found: Trainer) -> None:
        await self._trainers.touch(found)

    @staticmethod
    def _view(t: Trainer) -> TrainerView:
        return TrainerView(t, is_online(t))

    async def register(self, actor: Actor, owner: str, name: str, data: TrainerInput) -> TrainerView:
        """Says: here I am, and this is what I can train. The same call twice changes nothing; a call after a change
        replaces what it said, and brings back one that had left."""
        self._own(actor, owner)
        values = self._checked(name, data)
        found = await self._trainers.get(actor.username.lower(), name)
        if found is not None and found.owner_id != actor.user_id:
            raise NotAllowed  # the username was someone else's once
        if found is None:
            if await self._trainers.count_of(actor.user_id) >= settings.TRAINERS_MAX:
                raise TooManyTrainers(f"A person has at most {settings.TRAINERS_MAX} trainers")
            found = Trainer(owner_id=actor.user_id, owner=actor.username.lower(), name=name, **values)
            self._trainers.add(found)
        else:
            for key, value in values.items():
                setattr(found, key, value)
            found.left_at = None
        await self._trainers.flush()
        await self._trainers.touch(found)
        await self._trainers.commit()
        return self._view(found)

    async def heartbeat(self, actor: Actor, owner: str, name: str) -> TrainerView:
        found = await self.own(actor, owner, name)
        if found.left_at is not None:
            raise TrainerLeft
        await self._trainers.touch(found)
        await self._trainers.commit()
        return self._view(found)

    async def leave(self, actor: Actor, owner: str, name: str) -> None:
        """Says it goes away: it is offline now, and stays listed. Doing it again changes nothing."""
        found = await self.own(actor, owner, name)
        if found.left_at is None:
            found.left_at = datetime.now(UTC)
            await self._trainers.commit()

    async def get(self, actor: Actor, owner: str, name: str) -> TrainerView:
        return self._view(await self.own(actor, owner, name))

    async def list(
        self,
        actor: Actor,
        *,
        task_type: str | None = None,
        dataset: tuple[str, str] | None = None,
        online: bool | None = None,
    ) -> list[TrainerView]:
        """My trainers; with a dataset (that I can edit), also the ones others share and that can read its data.
        `task_type` keeps those that train that kind of task, `online` those that are (or are not) there."""
        modality: str | None = None
        if dataset is not None:
            found = await self._access.get_editable(actor, *dataset)
            modality = found.modality
        views = [self._view(t) for t in await self._trainers.usable_by(actor.user_id, with_shared=dataset is not None)]
        return [
            v
            for v in views
            if (task_type is None or task_type in v.trainer.task_types)
            and (modality is None or not v.trainer.modalities or modality in v.trainer.modalities)
            and (online is None or v.online == online)
        ]
