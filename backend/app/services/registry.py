"""What the registries of the programs that work for the platform (the preannotators, the trainers) have in common:
the name of one, the parameters it accepts, and the rule for whether it is there. A program says that it is there from
time to time; nobody has to notice that it stopped."""

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

PARAM_TYPES = ("string", "integer", "number", "boolean", "choice")
MAX_PARAMS = 50
MAX_CHOICES = 50
MAX_LANGUAGES = 50
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,99}$")
PARAM_NAME = re.compile(r"^[a-z][a-z0-9_]{0,49}$")


@dataclass(frozen=True)
class ParamInput:
    """A parameter a program accepts: what a person may set when it is asked to work (a threshold, a prompt, a
    learning rate)."""

    name: str
    type: str
    default: Any = None
    min: float | None = None
    max: float | None = None
    choices: list[str] = field(default_factory=list)
    description: str = ""


def is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def is_alive(last_seen_at: datetime, left_at: datetime | None, now: datetime, after_seconds: int) -> bool:
    """There: it did not leave, and it gave a sign of life not longer ago than `after_seconds`."""
    if left_at is not None:
        return False
    return now - last_seen_at <= timedelta(seconds=after_seconds)


def check_param(item: ParamInput, fail: type[Exception]) -> dict[str, Any]:
    """A parameter as it is kept, checked: its type, its default, its bounds, its choices. `fail` is the error that
    says it is not valid, so that each registry answers with its own."""
    if not PARAM_NAME.match(item.name):
        raise fail(f"The name of a parameter is lower case letters, digits and _: {item.name!r}")
    if item.type not in PARAM_TYPES:
        raise fail(f"The type of a parameter is one of {', '.join(PARAM_TYPES)}")
    if len(item.description) > 500:
        raise fail("The description of a parameter has at most 500 characters")
    numeric = item.type in ("integer", "number")
    if (item.min is not None or item.max is not None) and not numeric:
        raise fail(f"Only a number has bounds: {item.name}")
    if item.min is not None and item.max is not None and item.min > item.max:
        raise fail(f"The minimum of {item.name} is above its maximum")
    choices = list(dict.fromkeys(item.choices))
    if item.type == "choice":
        if not 1 <= len(choices) <= MAX_CHOICES or not all(isinstance(c, str) and 0 < len(c) <= 200 for c in choices):
            raise fail(f"A choice has 1 to {MAX_CHOICES} options of at most 200 characters: {item.name}")
    elif choices:
        raise fail(f"Only a choice has options: {item.name}")
    default, kind = item.default, item.type
    if default is not None:
        ok = (
            (kind == "string" and isinstance(default, str) and len(default) <= 5000)
            or (kind == "integer" and is_number(default) and float(default).is_integer())
            or (kind == "number" and is_number(default))
            or (kind == "boolean" and isinstance(default, bool))
            or (kind == "choice" and default in choices)
        )
        if not ok:
            raise fail(f"The default of {item.name} is not a {kind}")
        if numeric and ((item.min is not None and default < item.min) or (item.max is not None and default > item.max)):
            raise fail(f"The default of {item.name} is outside of its bounds")
    return {
        "name": item.name,
        "type": item.type,
        "default": default,
        "min": item.min,
        "max": item.max,
        "choices": choices,
        "description": item.description.strip(),
    }


def resolve_params(
    schema: list[dict[str, Any]], given: dict[str, Any], fail: type[Exception], who: str = "program"
) -> dict[str, Any]:
    """The parameters of a run: what a person gave, checked against what the program accepts, with the defaults
    of the ones they left out. A parameter it does not know, or a value that does not fit, is refused."""
    known = {p["name"]: p for p in schema}
    unknown = [k for k in given if k not in known]
    if unknown:
        raise fail(f"This {who} has no parameter {', '.join(sorted(unknown))}")
    out: dict[str, Any] = {}
    for name, spec in known.items():
        value = given.get(name, spec["default"])
        if value is None:
            continue
        kind = spec["type"]
        ok = (
            (kind == "string" and isinstance(value, str) and len(value) <= 5000)
            or (kind == "integer" and is_number(value) and float(value).is_integer())
            or (kind == "number" and is_number(value))
            or (kind == "boolean" and isinstance(value, bool))
            or (kind == "choice" and value in spec["choices"])
        )
        if not ok:
            raise fail(f"The value of {name} is not a {kind}")
        if kind in ("integer", "number") and (
            (spec["min"] is not None and value < spec["min"]) or (spec["max"] is not None and value > spec["max"])
        ):
            raise fail(f"The value of {name} is outside of its bounds")
        out[name] = int(value) if kind == "integer" else value
    return out
