"""What `model.publish(...)` sends, and what it checks before sending anything: the contract of the version, the
datasets it was trained on, and the evaluations that were made elsewhere. The checks are the platform's rules as far as
they can be told without it (the platform stays the judge); every problem is told at once."""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from myhug._models import DeclaredIn, EvaluationOut, ModelContract, ModelVersionOut, TrainedOnIn
from myhug._preannotator import Param

FREE_PREFIX = "x_"


@dataclass(frozen=True)
class Trained:
    """A dataset a version was trained on: `Trained("ada/reviews", version=3, split="train", rows=8000)`.
    `annotation`: the name of the annotation (a task of the dataset) whose answers it learnt from."""

    dataset: str
    version: int | None = None
    split: str | None = None
    task: str | None = None
    annotation: str | None = None
    rows: int | None = None
    role: str = "train"

    def body(self) -> dict[str, Any]:
        given = {
            "dataset": self.dataset, "version": self.version, "split": self.split, "task": self.task,
            "annotation": self.annotation, "rows": self.rows, "role": self.role,
        }  # fmt: skip
        return {k: v for k, v in given.items() if v is not None}


class Declared:
    """An evaluation made elsewhere: `Declared("ada/reviews", version=3, split="test", accuracy=0.91)`. The platform
    did not compute it and says so wherever it shows it. A metric that is not one of the task is a free one: its name
    starts with `x_`."""

    def __init__(
        self,
        dataset: str | None = None,
        *,
        version: int | None = None,
        split: str | None = None,
        task: str | None = None,
        items: int | None = None,
        shown: Sequence[str] | None = None,
        note: str = "",
        **metrics: float,
    ) -> None:
        self.dataset, self.version, self.split, self.task = dataset, version, split, task
        self.items, self.shown, self.note, self.metrics = items, shown, note, dict(metrics)

    def __repr__(self) -> str:
        return f"Declared({self.dataset!r}, split={self.split!r}, {self.metrics})"

    def body(self, task: str) -> dict[str, Any]:
        given = {
            "task": self.task or task, "metrics": self.metrics, "dataset": self.dataset,
            "dataset_version": self.version, "split": self.split, "items": self.items,
            "shown": list(self.shown) if self.shown is not None else None, "note": self.note,
        }  # fmt: skip
        return {k: v for k, v in given.items() if v is not None and v != ""}


@dataclass(frozen=True)
class Published:
    """What `publish` made: the version, the evaluations registered with it, and whether the version is new (`False`: a
    version with this label was there, nothing was sent again)."""

    version: ModelVersionOut
    evaluations: list[EvaluationOut]
    created: bool


@dataclass(frozen=True)
class Preview:
    """What `publish(dry_run=True)` found: nothing was sent, and nothing is wrong."""

    files: list[str]
    size_bytes: int
    evaluations: int
    exists: bool


@dataclass
class Prepared:
    """What is to be sent: the identity of the version, the evaluations to register, the datasets to look for."""

    identity: dict[str, Any] = field(default_factory=dict)
    declared: list[dict[str, Any]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def datasets(self) -> list[tuple[str, int | None]]:
        """The datasets named, with the version asked for, once each."""
        found = [(t["dataset"], t.get("version")) for t in self.identity.get("trained_on", [])]
        found += [(d["dataset"], d.get("dataset_version")) for d in self.declared if d.get("dataset")]
        return list(dict.fromkeys(found))


def _problems(where: str, error: ValidationError) -> list[str]:
    return [
        f"{where}{'.' + '.'.join(str(p) for p in e['loc']) if e['loc'] else ''}: {e['msg']}" for e in error.errors()
    ]


def _fields(given: Mapping[str, Any] | Sequence[Any] | None) -> list[dict[str, Any]]:
    """The fields of an input: `{"text": "text"}` (a name and its kind), or a list of dicts (`name`, `kind`...)."""
    if not given:
        return []
    if isinstance(given, Mapping):
        return [{"name": n, "kind": k} if isinstance(k, str) else {"name": n, **k} for n, k in given.items()]
    return [dict(f) for f in given]


def _param(given: Param | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(given, Mapping):
        return dict(given)
    return given.body()


def prepare(
    tasks: Sequence[str],
    *,
    label: str | None,
    input: Mapping[str, Any] | Sequence[Any] | None,
    output: Mapping[str, Any] | None,
    params: Iterable[Param | Mapping[str, Any]],
    hyperparameters: Mapping[str, Any] | None,
    trained_on: Iterable[Trained | Mapping[str, Any] | str],
    metrics: Iterable[Declared],
) -> Prepared:
    """Builds what is sent and checks it, all of it: the problems are in `.problems`, none stops at the first."""
    out = Prepared()
    if label is not None:
        out.identity["label"] = label
        if not label or len(label) > 50:
            out.problems.append("The label is 1 to 50 characters")
    params = list(params)
    if input or output or params:
        try:
            contract = {"input": _fields(input), "output": dict(output or {}), "params": [_param(p) for p in params]}
        except ValueError as error:
            out.problems.append(str(error))
        else:
            try:
                ModelContract.model_validate(contract)
                out.identity["contract"] = contract
            except ValidationError as error:
                out.problems += _problems("contract", error)
            task = (output or {}).get("task")
            if task and task not in tasks:
                out.problems.append(f"contract.output.task: the model does {', '.join(tasks)}, not {task}")
    if hyperparameters is not None:
        out.identity["hyperparameters"] = dict(hyperparameters)
        for key, value in hyperparameters.items():
            if value is not None and not isinstance(value, str | int | float | bool):
                out.problems.append(f"hyperparameters.{key}: a number, a text or a boolean, not {type(value).__name__}")
    links = [Trained(t) if isinstance(t, str) else t for t in trained_on]
    bodies = [t.body() if isinstance(t, Trained) else dict(t) for t in links]
    for n, body in enumerate(bodies):
        try:
            TrainedOnIn.model_validate(body)
        except ValidationError as error:
            out.problems += _problems(f"trained_on[{n}]", error)
    if bodies:
        out.identity["trained_on"] = bodies
    for n, evaluation in enumerate(metrics):
        task = evaluation.task or (tasks[0] if len(tasks) == 1 else None)
        if task is None:
            out.problems.append(f"metrics[{n}]: the model does several tasks ({', '.join(tasks)}): say which one")
            continue
        body = evaluation.body(task)
        if wrong := [k for k, v in body["metrics"].items() if isinstance(v, bool) or not math.isfinite(v)]:
            out.problems.append(f"metrics[{n}]: {', '.join(wrong)} must be a finite number")
            continue
        try:
            DeclaredIn.model_validate(body)
        except ValidationError as error:
            out.problems += _problems(f"metrics[{n}]", error)
            continue
        out.declared.append(body)
    return out


def metric_problems(
    known: Mapping[str, set[str]], declared: Sequence[dict[str, Any]], tasks: Sequence[str]
) -> list[str]:
    """The metrics that do not belong to their task (the platform lists them: `GET /api/metrics`)."""
    problems = []
    for n, body in enumerate(declared):
        task = body["task"]
        if task not in tasks:
            problems.append(f"metrics[{n}]: the model does {', '.join(tasks)}, not {task}")
            continue
        allowed = known.get(task)
        for name in body["metrics"]:
            if allowed is not None and name not in allowed and not name.startswith(FREE_PREFIX):
                problems.append(
                    f"metrics[{n}]: {name} is not a metric of {task}: use {', '.join(sorted(allowed))}, "
                    f"or a free one starting with {FREE_PREFIX}"
                )
    return problems


def dataset_problems(address: str, number: int | None, found: bool, versions: Iterable[int]) -> str | None:
    """Why a dataset that is named cannot be used, or None."""
    if not found:
        return f"No dataset {address}, or you cannot read it"
    if number is not None and number not in set(versions):
        return f"{address} has no version {number}"
    return None


def same_evaluation(done: Any, body: dict[str, Any]) -> bool:
    """Whether an evaluation the platform holds is the one a body would register: playing `publish` again must not
    register it twice."""
    return (
        done.source == "declared"
        and done.task == body["task"]
        and done.dataset == body.get("dataset")
        and done.split == body.get("split")
        and (body.get("dataset_version") in (None, done.dataset_version))
        and dict(done.results) == body["metrics"]
    )


def files_of(files: str | Path | Sequence[str | Path] | None) -> tuple[list[str | Path], Path | None, list[str]]:
    """What `files` names: a folder (all its files), a file, or a list of files. And what is wrong with it."""
    if files is None:
        return [], None, []
    if isinstance(files, str | Path):
        path = Path(files)
        if path.is_dir():
            return [], path, []
        if path.is_file():
            return [path], None, []
        return [], None, [f"files: {path} is neither a file nor a folder"]
    missing = [f"files: {p} is not a file" for p in files if not Path(p).is_file()]
    return list(files), None, missing


__all__ = ["Declared", "Param", "Preview", "Published", "Trained"]
