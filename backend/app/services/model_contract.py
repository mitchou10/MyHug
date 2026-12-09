"""The contract of a version and its label, checked when the version is made. The shape is checked by the schema; what
needs the model or the registry of parameters is checked here."""

import json
import re
from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import Any

from app.models.annotation import TASK_TYPES as known_tasks
from app.services.errors import InvalidContract
from app.services.registry import ParamInput, check_param

LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,49}$")
MAX_HYPERPARAMETERS_BYTES = 10_000


@dataclass(frozen=True)
class Identity:
    """What a version says of itself when it is made: checked, ready to be kept."""

    contract: dict | None = None
    label: str | None = None
    hyperparameters: dict | None = None
    # The datasets it was trained on, as `ModelVersionDataset` keeps them.
    trained_on: list[dict] = dc_field(default_factory=list)


def check_label(label: str | None) -> str | None:
    """The author's name for a version (`1.2.0`, `rc1`): not a number, which would look like the number of a version."""
    if label is None:
        return None
    label = label.strip()
    if not LABEL.match(label):
        raise InvalidContract("A label is letters, digits and . _ + -, from 1 to 50 characters, starting with one")
    if label.isdigit():
        raise InvalidContract("A label is not a number: the platform numbers the versions itself")
    return label


def check_hyperparameters(given: dict[str, Any] | None) -> dict[str, Any] | None:
    if given is None:
        return None
    for key, value in given.items():
        if isinstance(value, float) and value != value or value in (float("inf"), float("-inf")):  # noqa: PLR0124
            raise InvalidContract(f"The hyperparameter {key} is not a finite number")
    if len(json.dumps(given)) > MAX_HYPERPARAMETERS_BYTES:
        raise InvalidContract(f"The hyperparameters take at most {MAX_HYPERPARAMETERS_BYTES} bytes")
    return given


def _distinct(names: list[str], what: str) -> None:
    if len(set(names)) != len(names):
        raise InvalidContract(f"The names of the {what} are all different")


def check_contract(contract: dict[str, Any] | None, model_tasks: list[str]) -> dict | None:
    """The contract as it is kept. Refuses a task the platform does not know (with the list of the ones it knows) or
    that the model does not say it does, labels and fields that repeat, a column on something that is not a table, and
    a parameter that is not valid."""
    if contract is None:
        return None
    for field in contract["input"]:
        _check_field(field)
    out = contract["output"]
    for field in [*out["fields"], *([out["value"]] if out.get("value") else [])]:
        _check_field(field)
    _distinct([f["name"] for f in contract["input"]], "input fields")
    _distinct([f["name"] for f in out["fields"]], "output fields")
    task = out.get("task")
    if task is not None:
        if task not in known_tasks:
            raise InvalidContract(
                f"This kind of task is not known: {task}. The known ones are {', '.join(known_tasks)}"
            )
        if task not in model_tasks:
            raise InvalidContract(f"The model does not say it does {task}: it does {', '.join(model_tasks)}")
    if out.get("labels") is not None:
        _distinct(out["labels"], "labels")
        if task in ("regression",):
            raise InvalidContract("A regression has a value, not labels")
    if out.get("value") is not None and task not in (None, "regression"):
        raise InvalidContract("Only a regression has a value")
    params = [
        check_param(
            ParamInput(p["name"], p["type"], p["default"], p["min"], p["max"], p["choices"], p["description"]),
            InvalidContract,
        )
        for p in contract["params"]
    ]
    _distinct([p["name"] for p in params], "parameters")
    return {**contract, "params": params}


def _check_field(field: dict[str, Any]) -> None:
    if field.get("columns") and field["kind"] != "table":
        raise InvalidContract(f"Only a table has columns: {field['name']}")
    if field.get("shape") and any(d is not None and d < 1 for d in field["shape"]):
        raise InvalidContract(f"A dimension is 1 or more, or null when it varies: {field['name']}")
    if field.get("columns"):
        _distinct([c["name"] for c in field["columns"]], f"columns of {field['name']}")
