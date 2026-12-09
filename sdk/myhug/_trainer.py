"""What the blocking `serve` and the asyncio `aserve` of a trainer share: the job a trainer is given, the rows it reads,
the predictions it makes, the checks of what it gives back, and the measures of its run. Nothing here talks to the
server."""

import importlib
import json
import math
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any

from myhug import hardware
from myhug._transfer import LocalFile

# What a trainer can be given (what the platform makes files of), and what the platform scores by itself.
TASK_TYPES = ("classification", "ner", "qa", "row_label", "regression")
SCORED = ("classification", "row_label", "regression")
MAX_ERROR = 500
CONTENT_TYPES = {".json": "application/json", ".jsonl": "application/x-ndjson", ".txt": "text/plain"}


class InvalidArtifact(ValueError):
    """What a trainer gave back is not what the platform takes: the problems are in the message."""


class Stopped(Exception):
    """A person stopped the job. Raised by `job.report` so that a long training ends where it is; `serve` catches it."""


# ---- the rows


class Row(dict):
    """A row of the data: the fields as the platform gives them (`split`, `row_index`, `text` or `columns` and `values`,
    and `answer` for a row to train on, `key` for a row held out), with the usual ones as properties."""

    @property
    def text(self) -> str:
        return self.get("text", "")

    @property
    def answer(self) -> dict[str, Any]:
        return self.get("answer", {})

    @property
    def label(self) -> str | None:
        """The label of a classification row."""
        return self.answer.get("label")

    @property
    def value(self) -> float | None:
        """The number of a regression row."""
        return self.answer.get("value")

    def cells(self) -> dict[str, Any]:
        """The cells of a row of a table, by column name."""
        return dict(zip(self.get("columns", []), self.get("values", []), strict=False))


class Rows:
    """Rows of a file (read line by line, again each time they are iterated: nothing is held) or of a list. `len` is how
    many there are. `to_pandas()` and `to_arrow()` give a table when `pandas` or `pyarrow` is installed."""

    def __init__(self, source: Path | Sequence[dict[str, Any]], count: int | None = None) -> None:
        self._source = source
        self._count = count if count is not None else (len(source) if not isinstance(source, Path) else 0)

    def __len__(self) -> int:
        return self._count

    def __iter__(self) -> Iterator[Row]:
        if isinstance(self._source, Path):
            with self._source.open(encoding="utf-8") as handle:
                for line in handle:
                    if line.strip():
                        yield Row(json.loads(line))
        else:
            for record in self._source:
                yield Row(record)

    def to_pandas(self) -> Any:
        pandas = importlib.import_module("pandas")  # an optional dependency
        return pandas.DataFrame(list(self))

    def to_arrow(self) -> Any:
        pyarrow = importlib.import_module("pyarrow")  # an optional dependency
        return pyarrow.Table.from_pylist(list(self))


def rows_from(items: Iterable[Any], task_type: str, *, held_out: bool = False, start: int = 0) -> list[dict[str, Any]]:
    """Rows from what is easy to write: `("great film", "pos")` (or `("12.5 m²", 120000)`) for a row to train on, a
    text for a row held out; a dict is kept as it is. For `dry_run`."""
    made: list[dict[str, Any]] = []
    for n, item in enumerate(items, start):
        if isinstance(item, dict):
            key = {"key": f"held out:{n}"} if held_out else {}
            made.append({"split": "held out" if held_out else "train", "row_index": n, **key, **item})
            continue
        record: dict[str, Any] = {"split": "held out" if held_out else "train", "row_index": n}
        if held_out:
            record.update({"key": f"held out:{n}", "text": str(item)})
        else:
            text, answer = item
            record["text"] = str(text)
            record["answer"] = {"value": answer} if task_type == "regression" else {"label": answer}
        made.append(record)
    return made


# ---- the task


class TrainTask:
    """The task of a job: its type, its labels (by name), its configuration, and the helpers that build a prediction."""

    def __init__(
        self,
        type: str,
        labels: Iterable[str] = (),
        *,
        id: str = "",
        name: str = "",
        config: dict[str, Any] | None = None,
    ) -> None:
        self.type = type
        self.id = id
        self.name = name
        self.config = config or {}
        self.labels = list(labels)

    def __repr__(self) -> str:
        return f"TrainTask({self.type!r}, labels={self.labels})"

    def label(self, name: str) -> str:
        """`classification` and `row_label`: the label predicted, by its name."""
        if name not in self.labels:
            raise ValueError(f"The task has no label {name!r}: its labels are {', '.join(self.labels) or 'none'}")
        return name

    def value(self, number: float) -> float:
        """`regression`: the number predicted."""
        if isinstance(number, bool) or not isinstance(number, int | float) or not math.isfinite(number):
            raise ValueError(f"A prediction is a finite number, not {number!r}")
        return float(number)


def check_prediction(task: TrainTask, prediction: Any) -> Any:
    """The prediction as it is sent, or ValueError saying what is wrong."""
    if task.type == "regression":
        return task.value(prediction)
    if not isinstance(prediction, str):
        raise ValueError(f"A prediction is the name of a label, not {prediction!r}")
    return task.label(prediction)


# ---- the job


@dataclass
class Artifact:
    """What a training gives back: where the model was saved (a file or a folder), the link to its code if it wants
    (`{"url": "https://github.com/...", "ref": "...", "entrypoint": "..."}`), and the predictions on the rows held out
    if it did not use `job.predict_validation`."""

    path: str | Path
    code: dict[str, Any] | None = None
    predictions: list[Any] | None = None
    message: str = ""


class Job:
    """A training job, as `train` is given it.

    - `job.task`: the type and the labels. `job.params`: the hyperparameters, defaults filled in.
    - `job.train`: the rows to learn from, each with its `answer`. `job.validation`: the rows held out, with no answer.
    - `job.report(step=..., loss=..., metrics={...}, log="...")`: says how far it is; raises `Stopped` when a person
      stopped the job (and `job.stopped` says it too).
    - `job.predict_validation(fn)`: the predictions on the rows held out: `fn(rows)` gives one prediction for each."""

    def __init__(
        self,
        task: TrainTask,
        params: dict[str, Any],
        train: Rows,
        validation: Rows,
        *,
        id: str = "",
        send: Callable[[dict[str, Any]], bool] | None = None,
        stop: threading.Event | None = None,
    ) -> None:
        self.id = id
        self.task = task
        self.params = params
        self.train = train
        self.validation = validation
        self.predictions: list[dict[str, Any]] | None = None
        self._send = send
        self._stopped = False
        self._event = stop
        self.reports: list[dict[str, Any]] = []

    @property
    def stopped(self) -> bool:
        return self._stopped or (self._event is not None and self._event.is_set())

    def stop(self) -> None:
        """Told by `serve` when the heartbeat says a person stopped the job."""
        self._stopped = True

    def report(
        self,
        step: str | None = None,
        *,
        progress: float | None = None,
        loss: float | None = None,
        metrics: dict[str, float] | None = None,
        log: str | Sequence[str] | None = None,
    ) -> None:
        """Says how far it is: a step (`"epoch 2/5"`), `progress` (0 to 1: the time left is told from it), the loss,
        other numbers, a line or two of log. Shown as what the trainer says: the platform measured none of it."""
        body: dict[str, Any] = {}
        if step is not None:
            body["step"] = step
        if progress is not None:
            body["progress"] = float(progress)
        numbers = dict(metrics or {})
        if loss is not None:
            numbers["loss"] = loss
        if numbers:
            body["metrics"] = {k: float(v) for k, v in numbers.items()}
        if log:
            body["log"] = [log] if isinstance(log, str) else list(log)
        self.reports.append(body)
        if self._send is not None and self._send(body):
            self._stopped = True
        if self.stopped:
            raise Stopped

    def predict_validation(self, fn: Callable[[list[Row]], Sequence[Any]], batch: int = 500) -> list[dict[str, Any]]:
        """Calls `fn(rows)` on the rows held out, `batch` at a time, and keeps what it gives: one prediction for each
        row, in the same order (`task.label(...)`, `task.value(...)`, or the plain label or number)."""
        made: list[dict[str, Any]] = []
        rows = list(self.validation)
        for start in range(0, len(rows), batch):
            chunk = rows[start : start + batch]
            given = list(fn(chunk))
            if len(given) != len(chunk):
                raise InvalidArtifact(f"{len(chunk)} rows were given to predict, {len(given)} predictions came back")
            made += [
                {"key": row["key"], "prediction": check_prediction(self.task, p)}
                for row, p in zip(chunk, given, strict=True)
            ]
        self.predictions = made
        return made


# ---- what it gives back


def files_of(path: str | Path) -> list[LocalFile]:
    """The files of a model saved in a file or a folder (the paths in the version are relative to the folder)."""
    root = Path(path)
    if root.is_file():
        found = [root]
        base = root.parent
    elif root.is_dir():
        found = sorted(p for p in root.rglob("*") if p.is_file())
        base = root
    else:
        raise InvalidArtifact(f"{root} is not a file or a folder")
    files = [
        LocalFile(source=p, path=p.relative_to(base).as_posix(), content_type=CONTENT_TYPES.get(p.suffix.lower()))
        for p in found
        if p.stat().st_size > 0  # an empty file cannot be sent
    ]
    if not files:
        raise InvalidArtifact(f"{root} holds no file with something in it: save the model there")
    return files


def finish(job: Job, produced: Any) -> tuple[Artifact, list[LocalFile], list[dict[str, Any]]]:
    """What `train` returned, checked: the artifact, its files, and the predictions to send (none for a kind of task the
    platform does not score yet). Raises InvalidArtifact telling the problem."""
    artifact = produced if isinstance(produced, Artifact) else Artifact(produced) if produced is not None else None
    if artifact is None:
        raise InvalidArtifact("train(job) returns where the model was saved: a path, or Artifact(path)")
    files = files_of(artifact.path)
    predictions: list[dict[str, Any]] = []
    if job.task.type in SCORED:
        if artifact.predictions is not None:
            held = list(job.validation)
            if len(artifact.predictions) != len(held):
                raise InvalidArtifact(f"{len(held)} rows are held out, {len(artifact.predictions)} predictions given")
            try:
                predictions = [
                    {"key": row["key"], "prediction": check_prediction(job.task, p)}
                    for row, p in zip(held, artifact.predictions, strict=True)
                ]
            except ValueError as error:
                raise InvalidArtifact(str(error)) from None
        elif job.predictions is not None:
            predictions = job.predictions
        else:
            raise InvalidArtifact(
                "Predict the rows held out: job.predict_validation(fn), or Artifact(path, predictions=[...])"
            )
    return artifact, files, predictions


# ---- the measures of the run


class Measure:
    """Times the run and, when CodeCarbon is installed, measures its energy. What it finds is sent as declared: the
    platform cannot see it."""

    seconds: float = 0.0
    energy_kwh: float | None = None

    def __init__(self, energy: bool = True) -> None:
        self._wanted = energy
        self._tracker: Any = None

    def __enter__(self) -> "Measure":
        if self._wanted:
            try:
                carbon = importlib.import_module("codecarbon")  # optional
                self._tracker = carbon.EmissionsTracker(save_to_file=False, log_level="error")
                self._tracker.start()
            except Exception:  # noqa: BLE001 - a missing or broken tracker must not stop a training
                self._tracker = None
        self._start = time.perf_counter()
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self.seconds = time.perf_counter() - self._start
        if self._tracker is not None:
            try:
                self._tracker.stop()
                data = self._tracker.final_emissions_data
                energy = getattr(data, "energy_consumed", None)
                self.energy_kwh = float(energy) if energy is not None and math.isfinite(energy) else None
            except Exception:  # noqa: BLE001
                self.energy_kwh = None

    def declared(self) -> dict[str, Any]:
        body: dict[str, Any] = {"seconds": round(self.seconds, 3), "hardware": hardware.detect()}
        if self.energy_kwh is not None:
            body["energy_kwh"] = self.energy_kwh
        return body


# ---- the claim and the answers


@dataclass(frozen=True)
class Claim:
    id: str
    lease: str
    task: TrainTask
    params: dict[str, Any]
    train: dict[str, Any]
    held_out: dict[str, Any]


def parse_claim(answer: dict[str, Any]) -> Claim | None:
    """The job in an answer of `claim`, or None when there is nothing to do."""
    if not answer.get("lease"):
        return None
    task = answer["task"]
    data = answer.get("data", {})
    return Claim(
        id=answer["job"],
        lease=answer["lease"],
        task=TrainTask(
            task["type"],
            [label["name"] for label in answer.get("labels", [])],
            id=task["id"],
            name=task["name"],
            config=task.get("config", {}),
        ),
        params=answer.get("params", {}),
        train=data.get("train", {}),
        held_out=data.get("held_out", {}),
    )


def fail_reason(error: BaseException) -> str:
    return f"{type(error).__name__}: {error}"[:MAX_ERROR]


@dataclass
class Served:
    """What `serve` did before it stopped."""

    done: int = 0
    failed: int = 0
    stopped: int = 0
    lost: int = 0  # jobs whose lease ended while it worked: they went elsewhere
    versions: list[str] = field(default_factory=list)  # `owner/name` and number of each version made


def result_body(lease: str, predictions: list[dict[str, Any]], declared: dict[str, Any]) -> dict[str, Any]:
    return {"lease": lease, "predictions": predictions, **declared}
