"""Writing a preannotator and running it.

The SDK gives only the contract. A person writes the model; `serve` does the rest: it registers the preannotator, says
it is there, takes batches of rows, calls `predict`, sends what it made, and leaves when it is stopped.

    class Mood(Preannotator):
        name = "ada/mood"                      # `owner/name`: the owner is the person who runs it
        task_types = ("classification",)

        def predict(self, task, items):
            return [task.label("pos" if "good" in item.text else "neg") for item in items]

    serve(Mood())

`predict(task, items)` gives one result for each item, in the same order: `task.label(...)`, `task.entities(...)`,
`task.value(...)`, `task.answers(...)`, `task.cells(...)`, `task.multilabel(...)`, `task.describe(...)`,
`task.boxes(...)`, `task.polygons(...)`, `task.lines(...)`, `task.keypoints(...)`, `task.column(item, ...)`, or
`Failed("why")` for an item that cannot be done (the rest of the batch is kept). It may be a coroutine function. A task
on images gives `item.image`: `item.image.read()` is the file. A task that describes the columns gives `item.column`
(its name and a few values). `dry_run` tries it without a server."""

import asyncio
import inspect
import logging
import signal
import threading
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, ClassVar

from myhug import errors
from myhug._preannotator import (
    TASK_TYPES,
    Batch,
    Column,
    Failed,
    Image,
    InvalidResult,
    Item,
    Media,
    Param,
    PredictTask,
    Result,
    Served,
    checked,
    failing,
    parse_claim,
    results_body,
)
from myhug.client import Client

log = logging.getLogger("myhug.preannotator")

__all__ = [
    "Column",
    "Failed",
    "Image",
    "InvalidResult",
    "Item",
    "Media",
    "Param",
    "PredictTask",
    "Preannotator",
    "Result",
    "Served",
    "serve",
]

MAX_WAIT = 30.0


class Preannotator:
    """The contract. A subclass says what it is and what it can do, and writes `predict`."""

    name: ClassVar[str]  # `owner/name`
    task_types: ClassVar[
        Sequence[str]
    ]  # of: classification, ner, qa, row_label, regression, cell_review, image_*, audio_*, video_*
    version: ClassVar[str] = ""
    description: ClassVar[str] = ""
    modalities: ClassVar[Sequence[str]] = ()  # empty: any of the ones its tasks read
    languages: ClassVar[Sequence[str]] = ()
    max_batch: ClassVar[int] = 100  # the most items it takes at once
    params: ClassVar[Sequence[Param]] = ()  # what a person may set when asking it to work
    shared: ClassVar[bool] = False  # usable by the people who can edit the dataset, not only by its owner

    def setup(self) -> None:
        """Called once, before it registers: load the model here, so that it is not "online" while it is not ready."""

    def predict(self, task: PredictTask, items: list[Item]) -> Sequence[Result | dict[str, Any]]:
        """One result for each item, in the same order. Raise nothing for one bad item: give `Failed("why")`."""
        raise NotImplementedError("A preannotator writes predict(task, items)")

    # ---- what it says it is

    @property
    def owner(self) -> str:
        return self.address()[0]

    def address(self) -> tuple[str, str]:
        name = getattr(type(self), "name", "")
        owner, _, short = str(name).partition("/")
        if not owner or not short or "/" in short:
            raise ValueError(f"name is `owner/name` (the person who runs it, and its name), got {name!r}")
        return owner, short

    def registration(self) -> dict[str, Any]:
        """The body of the registration, checked before anything is sent."""
        self.address()
        types = list(getattr(type(self), "task_types", ()))
        if not types:
            raise ValueError(f"task_types is the kinds of task it answers: {', '.join(TASK_TYPES)}")
        if unknown := [t for t in types if t not in TASK_TYPES]:
            raise ValueError(f"It cannot answer {', '.join(unknown)} (yet): {', '.join(TASK_TYPES)}")
        if not 1 <= self.max_batch <= 2000:
            raise ValueError("max_batch is between 1 and 2000")
        return {
            "version": self.version,
            "description": self.description,
            "task_types": types,
            "modalities": list(self.modalities),
            "languages": list(self.languages),
            "max_batch": self.max_batch,
            "params": [p.body() for p in self.params],
            "shared": self.shared,
        }

    # ---- trying it

    def task(self, type: str, labels: Iterable[str] = (), **params: Any) -> PredictTask:
        """A task for a trial: `p.dry_run(p.task("classification", ["pos", "neg"]), ["great film"])`."""
        defaults = {p.name: p.default for p in self.params if p.default is not None}
        return PredictTask(type, labels, params={**defaults, **params})

    def dry_run(
        self, task: PredictTask, items: Iterable[str | Path | Image | Media | Column | dict[str, Any] | Item]
    ) -> list[Result]:
        """Calls `predict` on the items (texts, files of images, rows `{"column": value}`, or `Item`s) and checks that
        what it gives is of the right shape for the task, as the platform will. Raises `InvalidResult` telling every
        problem; gives the results otherwise. Nothing is sent anywhere."""
        if task.type not in getattr(type(self), "task_types", ()):
            raise ValueError(f"This preannotator answers {', '.join(self.task_types)}, not {task.type}")
        made = [Item.sample(x, n) for n, x in enumerate(items)]
        results, problems = checked(task, made, call(self.predict, task, made))
        if problems:
            raise InvalidResult("; ".join(problems))
        return results


def call(predict: Callable[..., Any], task: PredictTask, items: list[Item]) -> Any:
    """`predict(task, items)`, a coroutine function or not."""
    out = predict(task, items)
    if inspect.isawaitable(out):
        return asyncio.run(_await(out))
    return out


async def _await(awaitable: Any) -> Any:
    return await awaitable


# ---- serving


def _signals(stop: threading.Event) -> Callable[[], None]:
    """Stops cleanly on SIGINT and SIGTERM (only the main thread may install a handler). Gives what puts it back."""
    if threading.current_thread() is not threading.main_thread():
        return lambda: None
    old = {s: signal.signal(s, lambda *_: stop.set()) for s in (signal.SIGINT, signal.SIGTERM)}

    def restore() -> None:
        for s, handler in old.items():
            signal.signal(s, handler)

    return restore


def _wait_of(attempt: int, base: float) -> float:
    return min(base * 2**attempt, MAX_WAIT)


def serve(
    preannotator: Preannotator,
    client: Client | None = None,
    *,
    poll_every: float = 2.0,
    heartbeat_every: float = 30.0,
    stop: threading.Event | None = None,
    signals: bool = True,
    max_batches: int | None = None,
) -> Served:
    """Runs the preannotator until it is stopped (a signal, `stop.set()`, or `max_batches` batches). It registers (what
    it says is replaced each time), sends a heartbeat while it works, asks for a batch, calls `predict`, sends the
    results and asks again, waiting `poll_every` seconds when there is nothing to do. One item that fails does not fail
    its batch; a server that is busy or away is waited for. It leaves the registry when it ends.

    Without a client, `Client()` reads `MYHUG_URL` and `MYHUG_TOKEN`."""
    body = preannotator.registration()
    owner, name = preannotator.address()
    base = f"/api/preannotators/{owner}/{name}"
    own = client is None
    client = client or Client()
    stop = stop or threading.Event()
    restore = _signals(stop) if signals else (lambda: None)
    served = Served()

    def register() -> None:
        client.json("PUT", base, json=body)

    def beat() -> None:
        while not stop.wait(heartbeat_every):
            try:
                client.json("POST", f"{base}/heartbeat")
            except errors.Conflict:  # it left (or was taken away): say again what it is
                _try(register, "register again")
            except (errors.ConnectionFailed, errors.ApiError) as error:
                log.warning("heartbeat failed: %s", error)

    try:
        preannotator.setup()
        register()
        log.info("%s/%s is registered", owner, name)
        threading.Thread(target=beat, name="myhug-heartbeat", daemon=True).start()
        failed = 0
        while not stop.is_set() and (max_batches is None or served.batches + served.lost < max_batches):
            try:
                batch = parse_claim(client.json("POST", f"{base}/claim", json={}))
                failed = 0
                if batch is None:
                    stop.wait(poll_every)
                    continue
                _work(preannotator, client, base, batch, served)
            except errors.Conflict:  # it had left: register again
                register()
            except (errors.ConnectionFailed, errors.ServerError, errors.RateLimited) as error:
                log.warning("the server is not answering (%s): waiting", error)
                stop.wait(_wait_of(failed, poll_every))
                failed += 1
    finally:
        stop.set()
        restore()
        _try(lambda: client.json("DELETE", base), "leave")
        if own:
            client.close()
    return served


def _try(action: Callable[[], Any], what: str) -> None:
    try:
        action()
    except (errors.ConnectionFailed, errors.ApiError) as error:
        log.warning("could not %s: %s", what, error)


def _work(preannotator: Preannotator, client: Client, base: str, batch: Batch, served: Served) -> None:
    try:
        results, problems = checked(batch.task, batch.items, call(preannotator.predict, batch.task, batch.items))
        for problem in problems:
            log.warning("an item fails: %s", problem)
    except InvalidResult as error:
        log.error("the results are not valid, the batch fails: %s", error)
        results = failing(batch.items, error)
    except Exception as error:  # noqa: BLE001 - what the model raises is not ours to know: the batch fails, it goes on
        log.exception("predict raised, the batch fails")
        results = failing(batch.items, error)
    try:
        client.json("POST", f"{base}/results", json=results_body(batch.lease, batch.items, results), retry=True)
    except errors.Conflict:  # the lease ended and the rows went elsewhere, or the run was stopped
        log.warning("the results of a batch were not wanted any more")
        served.lost += 1
        return
    served.add(results)
