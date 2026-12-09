"""Writing a trainer and running it.

The SDK gives only the contract. A person writes the training; `serve` does the rest: it registers the trainer, says it
is there while it works (even during a long `train`), takes a job, downloads the rows, calls `train`, sends the model
and the predictions, and leaves when it is stopped.

    class Mood(Trainer):
        name = "ada/mood"                      # `owner/name`: the owner is the person who runs it
        task_types = ("classification",)

        def train(self, job):
            model = fit(job.train)             # each row has .text and .label
            job.report(step="fitted", loss=0.1)
            save(model, "out/model.json")
            job.predict_validation(lambda rows: [job.task.label(model.predict(r.text)) for r in rows])
            return "out"                       # where the model was saved: a file or a folder

    serve(Mood())

The platform computes the score itself from the predictions on the rows it held out: nothing a trainer says of its
results is a score. What it says of its run (time, hardware, energy) is shown as declared. `dry_run` tries it on a few
rows with no server."""

import logging
import shutil
import tempfile
import threading
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, ClassVar

from myhug import errors, hardware
from myhug._preannotator import Param
from myhug._served import companion, folder_of
from myhug._trainer import (
    SCORED,
    TASK_TYPES,
    Artifact,
    Claim,
    InvalidArtifact,
    Job,
    Measure,
    Row,
    Rows,
    Served,
    Stopped,
    TrainTask,
    fail_reason,
    finish,
    parse_claim,
    result_body,
    rows_from,
)
from myhug._transfer import ATTEMPTS, LocalFile, read_part
from myhug.client import Client
from myhug.errors import ConnectionFailed, UploadError
from myhug.preannotator import _signals, _try, _wait_of
from myhug.preannotator import serve as serve_preannotator

log = logging.getLogger("myhug.trainer")

__all__ = [
    "Artifact",
    "InvalidArtifact",
    "Job",
    "Param",
    "Row",
    "Rows",
    "Served",
    "Stopped",
    "TrainTask",
    "Trainer",
    "serve",
]


class Trainer:
    """The contract. A subclass says what it is and what it can train, and writes `train`."""

    name: ClassVar[str]  # `owner/name`
    task_types: ClassVar[Sequence[str]]  # of: classification, ner, qa, row_label, regression
    version: ClassVar[str] = ""
    description: ClassVar[str] = ""
    modalities: ClassVar[Sequence[str]] = ()  # empty: any of the ones its tasks read
    languages: ClassVar[Sequence[str]] = ()
    max_jobs: ClassVar[int] = 1  # the most jobs it takes at once
    max_rows: ClassVar[int | None] = None  # the largest dataset it takes, in rows
    params: ClassVar[Sequence[Param]] = ()  # the hyperparameters a person may set when asking it to train
    shared: ClassVar[bool] = False  # usable by the people who can edit the dataset, not only by its owner
    # What it runs on: `{"kind": "gpu", "memory_gb": 64, "gpus": 1, "gpu_memory_gb": 24}`. Empty: this machine.
    hardware: ClassVar[dict[str, Any]] = {}

    def setup(self) -> None:
        """Called once, before it registers: load what it needs here, so it is not "online" while it is not ready."""

    def load(self, directory: Path) -> Callable[[Any, list[Any]], Sequence[Any]]:
        """Optional. Gives the function that proposes answers (`predict(task, items)`, as a preannotator writes it) from
        the files of a version this trainer made, downloaded under `directory`. A trainer that writes it also serves
        its models: it registers as a preannotator with the same name, and a person can ask it to propose answers for
        the rows nobody answered with a version it made."""
        raise NotImplementedError

    def serves_models(self) -> bool:
        return type(self).load is not Trainer.load

    def train(self, job: Job) -> Artifact | str | Path:
        """Trains on `job.train`, predicts `job.validation` (`job.predict_validation`) and gives back where the model
        was saved. Raise `Stopped` (or call `job.report`) to end cleanly when `job.stopped`."""
        raise NotImplementedError("A trainer writes train(job)")

    # ---- what it says it is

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
            raise ValueError(f"task_types is the kinds of task it trains: {', '.join(TASK_TYPES)}")
        if unknown := [t for t in types if t not in TASK_TYPES]:
            raise ValueError(f"It cannot train {', '.join(unknown)} (yet): {', '.join(TASK_TYPES)}")
        if not 1 <= self.max_jobs <= 16:
            raise ValueError("max_jobs is between 1 and 16")
        return {
            "version": self.version,
            "description": self.description,
            "task_types": types,
            "modalities": list(self.modalities),
            "languages": list(self.languages),
            "hardware": dict(self.hardware) or self._hardware(),
            "max_jobs": self.max_jobs,
            "max_rows": self.max_rows,
            "params": [p.body() for p in self.params],
            "shared": self.shared,
        }

    @staticmethod
    def _hardware() -> dict[str, Any]:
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

    # ---- trying it

    def task(self, type: str, labels: Iterable[str] = ()) -> TrainTask:
        """A task for a trial: `t.dry_run(t.task("classification", ["pos", "neg"]), [("great film", "pos"), ...])`."""
        return TrainTask(type, labels)

    def dry_run(
        self,
        task: TrainTask,
        rows: Iterable[Any],
        params: dict[str, Any] | None = None,
        *,
        validation: Iterable[Any] | None = None,
    ) -> Artifact:
        """Trains on a few rows in memory and checks that what it gives is of the right shape for the task, as `serve`
        will. `rows` are `(text, label)` pairs (`(text, number)` for a regression) or dicts as the platform gives them;
        `validation` the texts of the rows held out (by default the last fifth of `rows`, one at least). Gives the
        artifact, with its predictions; raises `InvalidArtifact` telling the problem. Nothing is sent anywhere."""
        if task.type not in getattr(type(self), "task_types", ()):
            raise ValueError(f"This trainer trains {', '.join(self.task_types)}, not {task.type}")
        everything = list(rows)
        if validation is None:
            held = max(1, len(everything) // 5)
            everything, kept = everything[:-held], everything[-held:]
            held_rows = rows_from([x[0] if isinstance(x, tuple) else x for x in kept], task.type, held_out=True)
        else:
            held_rows = rows_from(validation, task.type, held_out=True)
        train_rows = rows_from(everything, task.type)
        defaults = {p.name: p.default for p in self.params if p.default is not None}
        job = Job(task, {**defaults, **(params or {})}, Rows(train_rows), Rows(held_rows))
        artifact, _, predictions = finish(job, self.train(job))
        if task.type in SCORED:
            artifact.predictions = [p["prediction"] for p in predictions]
        return artifact


# ---- serving


def _download(client: Client, url: str, to: Path) -> Path:
    response = client.storage("GET", url)
    if not response.is_success:
        raise UploadError(f"The rows could not be read from the storage (HTTP {response.status_code})")
    to.write_bytes(response.content)
    return to


def _send_files(client: Client, base: str, job: Claim, files: list[LocalFile], message: str, code: dict | None) -> None:
    """Announces the files of the model and sends each part straight to the storage."""
    body: dict[str, Any] = {
        "lease": job.lease,
        "files": [{"path": f.path, "size": f.size, "content_type": f.content_type} for f in files],
        "message": message,
    }
    if code:
        body["code"] = code
    upload = client.json("POST", f"{base}/jobs/{job.id}/result/files", json=body)
    by_path = {f.path: f for f in files}
    for entry in upload["files"]:
        if entry["already_stored"]:
            continue
        for number in range(1, entry["parts_count"] + 1):
            data = read_part(by_path[entry["path"]], entry, number)
            for attempt in range(ATTEMPTS):
                signed = client.json(
                    "POST",
                    f"{base}/jobs/{job.id}/result/parts",
                    json={"lease": job.lease, "file_id": entry["id"], "numbers": [number]},
                    retry=True,
                )
                try:
                    if client.storage("PUT", signed["parts"][0]["url"], content=data).is_success:
                        break
                except ConnectionFailed:
                    pass
                client._sleep(client._retry.wait(attempt))
            else:
                raise UploadError(f"The part {number} of {entry['path']} did not reach the storage")


def _run(
    trainer: Trainer,
    client: Client,
    base: str,
    job: Claim,
    stops: dict[str, threading.Event],
    served: Served,
    energy: bool,
) -> None:
    """One job, from the rows to the version. A failure of the training is told with its reason; one of the server (the
    lease ended) is not ours to tell."""
    folder = Path(tempfile.mkdtemp(prefix="myhug-training-"))
    event = stops.setdefault(job.id, threading.Event())
    try:
        train = Rows(_download(client, job.train["url"], folder / "train.jsonl"), job.train.get("rows", 0))
        held = Rows(_download(client, job.held_out["url"], folder / "held_out.jsonl"), job.held_out.get("rows", 0))

        def send(body: dict[str, Any]) -> bool:
            try:
                return bool(
                    client.json("POST", f"{base}/jobs/{job.id}/progress", json={"lease": job.lease, **body})["stop"]
                )
            except (errors.ConnectionFailed, errors.ServerError, errors.RateLimited) as error:
                log.warning("could not say how it goes (%s): going on", error)  # a report is not worth a training
                return False

        work = Job(job.task, job.params, train, held, id=job.id, send=send, stop=event)
        try:
            with Measure(energy) as measure:
                produced = trainer.train(work)
                if work.stopped:
                    raise Stopped
            artifact, files, predictions = finish(work, produced)
            _send_files(client, base, job, files, artifact.message, artifact.code)
            made = client.json(
                "POST",
                f"{base}/jobs/{job.id}/result",
                json=result_body(job.lease, predictions, measure.declared()),
                retry=True,
            )
            served.done += 1
            served.versions.append(f"{made['model']}@{made['version']}")
        except Stopped:
            log.info("job %s was stopped", job.id)
            served.stopped += 1
        except errors.Conflict:
            raise
        except errors.ApiError as error:  # the platform did not take the result: the reason is the job's
            _fail(client, base, job, f"The platform refused the result: {error}")
            served.failed += 1
        except Exception as error:  # noqa: BLE001 - what a training raises is not ours to know: the job fails, it goes on
            log.exception("train raised, the job fails")
            _fail(client, base, job, fail_reason(error))
            served.failed += 1
    except errors.Conflict:  # the lease ended and the job went elsewhere, or a person stopped it
        log.warning("job %s is no longer ours", job.id)
        served.lost += 1
    finally:
        stops.pop(job.id, None)
        shutil.rmtree(folder, ignore_errors=True)


def _fail(client: Client, base: str, job: Claim, reason: str) -> None:
    _try(lambda: client.json("POST", f"{base}/jobs/{job.id}/fail", json={"lease": job.lease, "reason": reason}), "fail")


def _side(
    trainer: Trainer, client: Client, poll_every: float, heartbeat_every: float, stop: threading.Event
) -> threading.Thread | None:
    """The preannotator of a trainer that can serve what it made, in a thread of its own until `stop`."""
    if not trainer.serves_models():
        return None

    def fetch(address: str, version: int) -> Path:
        folder = folder_of(client.cache_dir, address, version)
        client.models.get(address).download(folder, version=version)
        return folder

    served = companion(trainer, fetch)
    thread = threading.Thread(
        target=lambda: serve_preannotator(
            served, client, poll_every=poll_every, heartbeat_every=heartbeat_every, stop=stop, signals=False
        ),
        name="myhug-serve-models",
        daemon=True,
    )
    thread.start()
    return thread


def serve(
    trainer: Trainer,
    client: Client | None = None,
    *,
    poll_every: float = 2.0,
    heartbeat_every: float = 30.0,
    stop: threading.Event | None = None,
    signals: bool = True,
    max_jobs: int | None = None,
    energy: bool = True,
) -> Served:
    """Runs the trainer until it is stopped (a signal, `stop.set()`, or `max_jobs` jobs). It registers (what it says is
    replaced each time), sends a heartbeat while it trains, asks for a job, trains, sends the model and the predictions,
    and asks again, waiting `poll_every` seconds when there is nothing to do. A job that raises fails with the reason;
    a server that is busy or away is waited for. It leaves the registry when it ends. Jobs are done one at a time.

    `energy`: measure the energy of each run with CodeCarbon when it is installed (sent as declared).
    Without a client, `Client()` reads `MYHUG_URL` and `MYHUG_TOKEN`."""
    body = trainer.registration()
    owner, name = trainer.address()
    base = f"/api/trainers/{owner}/{name}"
    own = client is None
    client = client or Client()
    stop = stop or threading.Event()
    restore = _signals(stop) if signals else (lambda: None)
    served = Served()
    stops: dict[str, threading.Event] = {}

    def register() -> None:
        client.json("PUT", base, json=body)

    def beat() -> None:
        while not stop.wait(heartbeat_every):
            try:
                for job_id in client.json("POST", f"{base}/heartbeat")["stop"]:
                    if job_id in stops:
                        stops[job_id].set()
            except errors.Conflict:  # it left (or was taken away): say again what it is
                _try(register, "register again")
            except (errors.ConnectionFailed, errors.ApiError) as error:
                log.warning("heartbeat failed: %s", error)

    side: threading.Thread | None = None
    try:
        trainer.setup()
        register()
        log.info("%s/%s is registered", owner, name)
        threading.Thread(target=beat, name="myhug-heartbeat", daemon=True).start()
        side = _side(trainer, client, poll_every, heartbeat_every, stop)
        failed = 0
        while not stop.is_set() and (
            max_jobs is None or served.done + served.failed + served.stopped + served.lost < max_jobs
        ):
            try:
                job = parse_claim(client.json("POST", f"{base}/claim"))
                failed = 0
                if job is None:
                    stop.wait(poll_every)
                    continue
                _run(trainer, client, base, job, stops, served, energy)
            except errors.Conflict:  # it had left: register again
                register()
            except (errors.ConnectionFailed, errors.ServerError, errors.RateLimited) as error:
                log.warning("the server is not answering (%s): waiting", error)
                stop.wait(_wait_of(failed, poll_every))
                failed += 1
    finally:
        stop.set()
        if side is not None:
            side.join()
        restore()
        _try(lambda: client.json("DELETE", base), "leave")
        if own:
            client.close()
    return served
