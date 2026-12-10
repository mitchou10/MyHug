"""What the blocking and the asyncio `serve_model` share: a call taken from the queue, the checks against the contract
of a version (the same rules as the platform, so that `dry_run` finds what the platform would refuse), and what a
runtime says of itself."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from myhug import hardware
from myhug._trainer import fail_reason

__all__ = ["Call", "InvalidAnswer", "Served", "fail_reason"]

MAX_CALLS = 1000
BINARY = ("image", "audio", "video")


class InvalidAnswer(ValueError):
    """What `predict` gave does not follow the output of the contract. `problems` lists them all."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


@dataclass
class Served:
    """What `serve_model` did before it stopped."""

    done: int = 0
    failed: int = 0  # calls told as failed: `predict` raised, or the answer did not follow the contract
    lost: int = 0  # calls whose lease ended while it worked: they went back to the queue
    versions: list[int] = field(default_factory=list)  # the versions it answered for, once each


@dataclass
class Call:
    id: str
    version: int
    input: Any
    params: dict[str, Any]


def parse_calls(body: Mapping[str, Any]) -> list[Call]:
    return [Call(str(c["id"]), int(c["version"]), c["input"], dict(c.get("params") or {})) for c in body["calls"]]


def contract_of(given: Any) -> dict[str, Any]:
    """A contract as a dict: the one the platform gives (a model of the SDK) or one written by hand."""
    if given is None:
        return {}
    if hasattr(given, "model_dump"):
        return given.model_dump(mode="json", exclude_none=True)
    return dict(given)


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _why_not(spec: Mapping[str, Any], value: Any) -> str | None:
    kind = spec.get("kind")
    if kind == "text":
        return None if isinstance(value, str) else "a text"
    if kind == "number":
        return None if _number(value) else "a finite number"
    if kind in BINARY:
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
        wanted = {c["name"] for c in spec.get("columns") or []}
        if wanted and (missing := wanted - {k for r in rows for k in r}):
            return f"rows with the columns {', '.join(sorted(missing))}"
    return None


def check_answer(contract: Mapping[str, Any], output: Any) -> None:
    """Raises `InvalidAnswer` with every problem when `output` does not follow the output of the contract."""
    spec = contract.get("output") or {}
    fields, labels, value = spec.get("fields") or [], spec.get("labels"), spec.get("value")
    problems: list[str] = []
    if fields:
        if not isinstance(output, dict):
            problems.append(f"The answer is an object with: {', '.join(f['name'] for f in fields)}")
        else:
            for one in fields:
                if one["name"] not in output:
                    problems.append(f"{one['name']} is missing")
                elif (why := _why_not(one, output[one["name"]])) is not None:
                    problems.append(f"{one['name']} must be {why}")
    elif value is not None:
        if (why := _why_not(value, output)) is not None:
            problems.append(f"The answer must be {why}")
    elif labels:
        names = output if isinstance(output, list) else [output]
        given = [n.get("label") if isinstance(n, dict) else n for n in names]
        if not given or any(g not in labels for g in given):
            problems.append(f"The answer is one of the labels of the version: {', '.join(labels)}")
    if problems:
        raise InvalidAnswer(problems)


_EXAMPLES: dict[str, Any] = {
    "text": "an example",
    "number": 1.0,
    "series": [0.0, 1.0, 0.0],
    "image": "https://example.test/image.png",
    "audio": "https://example.test/sound.wav",
    "video": "https://example.test/clip.mp4",
}


def example_input(contract: Mapping[str, Any]) -> Any:
    """An input that follows the contract: one value per field. Empty when the contract says nothing of its input."""
    fields = contract.get("input") or []
    made: dict[str, Any] = {}
    for one in fields:
        if one["kind"] == "table":
            columns = [c["name"] for c in one.get("columns") or []] or ["value"]
            made[one["name"]] = [dict.fromkeys(columns, 1.0)]
        else:
            made[one["name"]] = _EXAMPLES.get(one["kind"], "an example")
    return made


def example_params(contract: Mapping[str, Any], given: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The parameters of a call: what is given, completed by the defaults of the contract."""
    out = {p["name"]: p["default"] for p in contract.get("params") or [] if p.get("default") is not None}
    return {**out, **(given or {})}


def check_input(contract: Mapping[str, Any], value: Any) -> Any:
    """The input of a try as the platform queues it: the value alone is the one field of a version with one field."""
    fields = contract.get("input") or []
    if not fields:
        return value
    names = [f["name"] for f in fields]
    if len(fields) == 1 and not (isinstance(value, dict) and set(value) <= set(names) and names[0] in value):
        value = {names[0]: value}
    if not isinstance(value, dict):
        raise InvalidAnswer([f"The input is an object with: {', '.join(names)}"])
    problems = [f"{k} is not a field of this version" for k in value if k not in names]
    for one in fields:
        if one["name"] not in value:
            problems.append(f"{one['name']} is missing")
        elif (why := _why_not(one, value[one["name"]])) is not None:
            problems.append(f"{one['name']} must be {why}")
    if problems:
        raise InvalidAnswer(problems)
    return value


def machine() -> dict[str, Any]:
    """What this machine runs on, as the platform takes it."""
    seen = hardware.detect()
    cards = seen.get("gpus", [])
    body: dict[str, Any] = {"kind": "gpu" if cards else "cpu"}
    if seen.get("ram_gb"):
        body["memory_gb"] = seen["ram_gb"]
    if cards:
        body["gpus"] = len(cards)
        if memories := [c["memory_gb"] for c in cards if c.get("memory_gb")]:
            body["gpu_memory_gb"] = max(memories)
    return body
