"""What a call to a model carries, checked against the contract of the version: the input before anything is queued, the
parameters, and the answer a runtime gives back. The same rules at both ends, so that what is queued can be answered
and what is answered follows what the version said it gives."""

import math
from typing import Any

from app.services.errors import InputRejected, InvalidAnswer

BINARY_KINDS = ("image", "audio", "video")


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _why_not(field: dict[str, Any], value: Any) -> str | None:
    """Why a value is not one of the kind of a field (`text`, `image`...), or None."""
    kind = field["kind"]
    if kind == "text":
        return None if isinstance(value, str) else "a text"
    if kind == "number":
        return None if _number(value) else "a finite number"
    if kind in BINARY_KINDS:
        return None if isinstance(value, str) and value else f"a {kind} given by its address or as base64 text"
    if kind == "series":
        ok = (
            isinstance(value, list)
            and value
            and all(_number(v) or (isinstance(v, list) and all(map(_number, v))) for v in value)
        )
        return None if ok else "a list of numbers (or of lists of numbers)"
    if kind == "table":
        rows = value if isinstance(value, list) else [value]
        if not rows or not all(isinstance(r, dict) for r in rows):
            return "a row (an object), or a list of rows"
        wanted = {c["name"] for c in field.get("columns") or []}
        if wanted and (missing := wanted - {k for r in rows for k in r}):
            return f"rows with the columns {', '.join(sorted(missing))}"
        return None
    return None


def check_input(contract: dict | None, value: Any) -> Any:
    """The input as it is queued. With a contract, an object with one value for each field of the input (a version with
    a single field also takes the value alone); refuses every field that is not there or of the wrong kind, at once."""
    fields = (contract or {}).get("input") or []
    if not fields:
        return value
    names = [f["name"] for f in fields]
    if len(fields) == 1 and not (isinstance(value, dict) and set(value) <= set(names) and names[0] in value):
        value = {names[0]: value}
    if not isinstance(value, dict):
        raise InputRejected(f"The input is an object with: {', '.join(names)}")
    problems = [f"{k} is not a field of this version" for k in value if k not in names]
    for field in fields:
        if field["name"] not in value:
            problems.append(f"{field['name']} is missing")
        elif (why := _why_not(field, value[field["name"]])) is not None:
            problems.append(f"{field['name']} must be {why}")
    if problems:
        raise InputRejected("; ".join(problems))
    return value


def check_params(contract: dict | None, given: dict[str, Any]) -> dict[str, Any]:
    """The parameters of a call, with the defaults of the contract in. Refuses a name the version did not declare, a
    value of the wrong type or out of its bounds or choices, all at once."""
    declared = {p["name"]: p for p in (contract or {}).get("params") or []}
    problems = [f"{k} is not a parameter of this version" for k in given if k not in declared]
    out: dict[str, Any] = {}
    for name, p in declared.items():
        value = given.get(name, p.get("default"))
        if name not in given and value is None:
            continue
        kind = p["type"]
        ok = (
            isinstance(value, str)
            if kind == "string"
            else isinstance(value, int) and not isinstance(value, bool)
            if kind == "integer"
            else _number(value)
            if kind == "number"
            else isinstance(value, bool)
            if kind == "boolean"
            else value in (p.get("choices") or [])
        )
        if not ok:
            problems.append(
                f"{name} must be {'one of ' + ', '.join(p.get('choices') or []) if kind == 'choice' else kind}"
            )
        elif kind in ("integer", "number") and (
            (p.get("min") is not None and value < p["min"]) or (p.get("max") is not None and value > p["max"])
        ):
            problems.append(f"{name} must be between {p.get('min', '-∞')} and {p.get('max', '∞')}")
        else:
            out[name] = value
    if problems:
        raise InputRejected("; ".join(problems))
    return out


def check_answer(contract: dict | None, output: Any) -> None:
    """Whether what a runtime answered follows the output of the contract. Raises InvalidAnswer with every problem."""
    spec = (contract or {}).get("output") or {}
    fields, labels, value = spec.get("fields") or [], spec.get("labels"), spec.get("value")
    problems: list[str] = []
    if fields:
        if not isinstance(output, dict):
            problems.append(f"The answer is an object with: {', '.join(f['name'] for f in fields)}")
        else:
            for field in fields:
                if field["name"] not in output:
                    problems.append(f"{field['name']} is missing")
                elif (why := _why_not(field, output[field["name"]])) is not None:
                    problems.append(f"{field['name']} must be {why}")
    elif value is not None:
        if (why := _why_not(value, output)) is not None:
            problems.append(f"The answer must be {why}")
    elif labels:
        names = output if isinstance(output, list) else [output]
        given = [n.get("label") if isinstance(n, dict) else n for n in names]
        if not given or any(g not in labels for g in given):
            problems.append(f"The answer is one of the labels of the version: {', '.join(labels)}")
    if problems:
        raise InvalidAnswer("; ".join(problems))
