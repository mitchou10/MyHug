"""The preannotators: programs that make proposals and say, by themselves, that they are there and what they can do.
They register (the same call twice changes nothing), say from time to time that they are still there, and leave. Whether
one is online is worked out from its last sign of life: nobody has to notice that it stopped."""

import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import settings
from app.models import Preannotator
from app.models.dataset import MODALITIES
from app.repositories.preannotators import PreannotatorRepository
from app.services.actor import Actor
from app.services.annotations import IMPLEMENTED
from app.services.dataset_access import DatasetAccess
from app.services.errors import (
    InvalidPreannotator,
    NotAllowed,
    PreannotatorLeft,
    PreannotatorNotFound,
    TooManyPreannotators,
)

INTERACTIVE = ("image_detection", "image_segmentation")  # what a click can outline
PARAM_TYPES = ("string", "integer", "number", "boolean", "choice")
MAX_BATCH = 2000
MAX_PARAMS = 50
MAX_CHOICES = 50
MAX_LANGUAGES = 50
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
PARAM_NAME = re.compile(r"^[a-z][a-z0-9_]{0,49}$")


@dataclass(frozen=True)
class ParamInput:
    """A parameter a preannotator accepts: what a person may set when it is asked to work (a threshold, a prompt)."""

    name: str
    type: str
    default: Any = None
    min: float | None = None
    max: float | None = None
    choices: list[str] = field(default_factory=list)
    description: str = ""


@dataclass(frozen=True)
class PreannotatorInput:
    version: str = ""
    description: str = ""
    task_types: list[str] = field(default_factory=list)
    modalities: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    max_batch: int = 100
    params: list[ParamInput] = field(default_factory=list)
    shared: bool = False
    interactive: bool = False


@dataclass(frozen=True)
class PreannotatorView:
    preannotator: Preannotator
    online: bool


def _is_online(p: Preannotator, now: datetime) -> bool:
    if p.left_at is not None:
        return False
    return now - p.last_seen_at <= timedelta(seconds=settings.PREANNOTATOR_ONLINE_AFTER_SECONDS)


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _param(item: ParamInput) -> dict[str, Any]:
    """A parameter as it is kept, checked: its type, its default, its bounds, its choices."""
    if not PARAM_NAME.match(item.name):
        raise InvalidPreannotator(f"The name of a parameter is lower case letters, digits and _: {item.name!r}")
    if item.type not in PARAM_TYPES:
        raise InvalidPreannotator(f"The type of a parameter is one of {', '.join(PARAM_TYPES)}")
    if len(item.description) > 500:
        raise InvalidPreannotator("The description of a parameter has at most 500 characters")
    numeric = item.type in ("integer", "number")
    if (item.min is not None or item.max is not None) and not numeric:
        raise InvalidPreannotator(f"Only a number has bounds: {item.name}")
    if item.min is not None and item.max is not None and item.min > item.max:
        raise InvalidPreannotator(f"The minimum of {item.name} is above its maximum")
    choices = list(dict.fromkeys(item.choices))
    if item.type == "choice":
        if not 1 <= len(choices) <= MAX_CHOICES or not all(isinstance(c, str) and 0 < len(c) <= 200 for c in choices):
            raise InvalidPreannotator(f"A choice has 1 to {MAX_CHOICES} options of at most 200 characters: {item.name}")
    elif choices:
        raise InvalidPreannotator(f"Only a choice has options: {item.name}")
    default, kind = item.default, item.type
    if default is not None:
        ok = (
            (kind == "string" and isinstance(default, str) and len(default) <= 5000)
            or (kind == "integer" and _number(default) and float(default).is_integer())
            or (kind == "number" and _number(default))
            or (kind == "boolean" and isinstance(default, bool))
            or (kind == "choice" and default in choices)
        )
        if not ok:
            raise InvalidPreannotator(f"The default of {item.name} is not a {kind}")
        if numeric and ((item.min is not None and default < item.min) or (item.max is not None and default > item.max)):
            raise InvalidPreannotator(f"The default of {item.name} is outside of its bounds")
    return {
        "name": item.name,
        "type": item.type,
        "default": default,
        "min": item.min,
        "max": item.max,
        "choices": choices,
        "description": item.description.strip(),
    }


def is_online(p: Preannotator) -> bool:
    return _is_online(p, datetime.now(UTC))


def resolve_params(schema: list[dict[str, Any]], given: dict[str, Any]) -> dict[str, Any]:
    """The parameters of a run: what a person gave, checked against what the preannotator accepts, with the defaults
    of the ones they left out. A parameter it does not know, or a value that does not fit, is refused."""
    known = {p["name"]: p for p in schema}
    unknown = [k for k in given if k not in known]
    if unknown:
        raise InvalidPreannotator(f"This preannotator has no parameter {', '.join(sorted(unknown))}")
    out: dict[str, Any] = {}
    for name, spec in known.items():
        value = given.get(name, spec["default"])
        if value is None:
            continue
        kind = spec["type"]
        ok = (
            (kind == "string" and isinstance(value, str) and len(value) <= 5000)
            or (kind == "integer" and _number(value) and float(value).is_integer())
            or (kind == "number" and _number(value))
            or (kind == "boolean" and isinstance(value, bool))
            or (kind == "choice" and value in spec["choices"])
        )
        if not ok:
            raise InvalidPreannotator(f"The value of {name} is not a {kind}")
        if kind in ("integer", "number") and (
            (spec["min"] is not None and value < spec["min"]) or (spec["max"] is not None and value > spec["max"])
        ):
            raise InvalidPreannotator(f"The value of {name} is outside of its bounds")
        out[name] = int(value) if kind == "integer" else value
    return out


class PreannotatorService:
    def __init__(self, preannotators: PreannotatorRepository, access: DatasetAccess) -> None:
        self._preannotators = preannotators
        self._access = access

    @staticmethod
    def _checked(name: str, data: PreannotatorInput) -> dict[str, Any]:
        if not NAME.match(name):
            raise InvalidPreannotator("A name is lower case letters, digits, . _ and -, from 1 to 100 characters")
        if len(data.version) > 100 or len(data.description) > 1000:
            raise InvalidPreannotator("A version has at most 100 characters, a description 1000")
        types = list(dict.fromkeys(data.task_types))
        if not types:
            raise InvalidPreannotator("A preannotator answers at least one kind of task")
        unknown = [t for t in types if t not in IMPLEMENTED]
        if unknown:
            raise InvalidPreannotator(f"Unknown kind of task: {', '.join(unknown)}. Known: {', '.join(IMPLEMENTED)}")
        modalities = list(dict.fromkeys(data.modalities))
        if any(m not in MODALITIES for m in modalities):
            raise InvalidPreannotator(f"The kinds of data are among {', '.join(MODALITIES)}")
        languages = list(dict.fromkeys(lang.strip().lower() for lang in data.languages if lang.strip()))
        if len(languages) > MAX_LANGUAGES or any(len(lang) > 20 for lang in languages):
            raise InvalidPreannotator(f"At most {MAX_LANGUAGES} languages of at most 20 characters")
        if data.interactive and not any(t in INTERACTIVE for t in types):
            raise InvalidPreannotator(f"Only {', '.join(INTERACTIVE)} are answered interactively")
        if not 1 <= data.max_batch <= MAX_BATCH:
            raise InvalidPreannotator(f"A batch is from 1 to {MAX_BATCH} items")
        if len(data.params) > MAX_PARAMS:
            raise InvalidPreannotator(f"At most {MAX_PARAMS} parameters")
        params = [_param(p) for p in data.params]
        if len({p["name"] for p in params}) != len(params):
            raise InvalidPreannotator("Two parameters have the same name")
        return {
            "version": data.version.strip(),
            "description": data.description.strip(),
            "task_types": types,
            "modalities": modalities,
            "languages": languages,
            "max_batch": data.max_batch,
            "params": params,
            "shared": data.shared,
            "interactive": data.interactive,
        }

    @staticmethod
    def _own(actor: Actor, owner: str) -> None:
        if owner.lower() != actor.username.lower():
            raise NotAllowed

    async def own(self, actor: Actor, owner: str, name: str) -> Preannotator:
        """One of the actor's own, or PreannotatorNotFound (for someone else's it looks like it does not exist)."""
        found = await self._preannotators.get(owner.lower(), name)
        if found is None or found.owner_id != actor.user_id:
            raise PreannotatorNotFound
        return found

    async def usable(self, actor: Actor, owner: str, name: str) -> Preannotator:
        """A preannotator the actor may give work to: their own, or one that is shared. For anybody else it does not
        exist."""
        found = await self._preannotators.get(owner.lower(), name)
        if found is None or (found.owner_id != actor.user_id and not found.shared):
            raise PreannotatorNotFound
        return found

    async def touch(self, found: Preannotator) -> None:
        await self._preannotators.touch(found)

    @staticmethod
    def _view(p: Preannotator) -> PreannotatorView:
        return PreannotatorView(p, _is_online(p, datetime.now(UTC)))

    async def register(self, actor: Actor, owner: str, name: str, data: PreannotatorInput) -> PreannotatorView:
        """Says: here I am, and this is what I can do. The same call twice changes nothing; a call after a change
        replaces what it said, and brings back one that had left."""
        self._own(actor, owner)
        values = self._checked(name, data)
        found = await self._preannotators.get(actor.username.lower(), name)
        if found is not None and found.owner_id != actor.user_id:
            raise NotAllowed  # the username was someone else's once
        if found is None:
            if await self._preannotators.count_of(actor.user_id) >= settings.PREANNOTATORS_MAX:
                raise TooManyPreannotators(f"A person has at most {settings.PREANNOTATORS_MAX} preannotators")
            found = Preannotator(owner_id=actor.user_id, owner=actor.username.lower(), name=name, **values)
            self._preannotators.add(found)
        else:
            for key, value in values.items():
                setattr(found, key, value)
            found.left_at = None
        await self._preannotators.flush()
        await self._preannotators.touch(found)
        await self._preannotators.commit()
        return self._view(found)

    async def heartbeat(self, actor: Actor, owner: str, name: str) -> PreannotatorView:
        found = await self.own(actor, owner, name)
        if found.left_at is not None:
            raise PreannotatorLeft
        await self._preannotators.touch(found)
        await self._preannotators.commit()
        return self._view(found)

    async def leave(self, actor: Actor, owner: str, name: str) -> None:
        """Says it goes away: it is offline now, and stays listed. Doing it again changes nothing."""
        found = await self.own(actor, owner, name)
        if found.left_at is None:
            found.left_at = datetime.now(UTC)
            await self._preannotators.commit()

    async def get(self, actor: Actor, owner: str, name: str) -> PreannotatorView:
        return self._view(await self.own(actor, owner, name))

    async def list(
        self,
        actor: Actor,
        *,
        task_type: str | None = None,
        dataset: tuple[str, str] | None = None,
        online: bool | None = None,
    ) -> list[PreannotatorView]:
        """My preannotators; with a dataset (that I can edit), also the ones others share and that can read its data.
        `task_type` keeps those that answer that kind of task, `online` those that are (or are not) there."""
        modality: str | None = None
        if dataset is not None:
            found = await self._access.get_editable(actor, *dataset)
            modality = found.modality
        views = [
            self._view(p) for p in await self._preannotators.usable_by(actor.user_id, with_shared=dataset is not None)
        ]
        return [
            v
            for v in views
            if (task_type is None or task_type in v.preannotator.task_types)
            and (modality is None or not v.preannotator.modalities or modality in v.preannotator.modalities)
            and (online is None or v.online == online)
        ]
