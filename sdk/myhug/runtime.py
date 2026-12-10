"""Serving a model: the program that answers the calls to a model of the platform.

The SDK gives only the contract. A person writes `predict`; `serve_model` does the rest: it registers the program as
a runtime of the model (what it says is replaced each time), says it is there with a heartbeat, asks for calls, calls
`predict` for each, sends the answer or the reason of the failure, and leaves when it is stopped. The platform calls
nothing: the program asks, so it can be behind a firewall, on a laptop or on a cluster with no address.

    class Mood(ModelRuntime):
        name = "ada/mood"                       # the model: `owner/name`
        versions = ("latest",)                  # numbers, or `latest`
        max_calls = 4                           # the most calls it takes at once

        def load(self, version, directory):     # optional: the files of a version, downloaded under `directory`
            self.weights[version] = read(directory / "weights.json")

        def predict(self, version, inputs, params):
            return {"label": classify(self.weights[version], inputs["text"])}

    serve_model(Mood())

`inputs` and the answer follow the contract of the version (the platform checks both: an answer that does not follow
it fails the call, and the caller never gets it). `dry_run` tries `predict` on an example of a contract with no
server."""

import asyncio
import inspect
import json
import logging
import socket
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, ClassVar

from myhug import errors
from myhug._preannotator import Param
from myhug._runtime import (
    Call,
    InvalidAnswer,
    Served,
    check_answer,
    check_input,
    contract_of,
    example_input,
    example_params,
    fail_reason,
    machine,
    parse_calls,
)
from myhug._served import folder_of
from myhug.client import Client
from myhug.preannotator import _signals, _try, _wait_of

log = logging.getLogger("myhug.runtime")

__all__ = ["InvalidAnswer", "ModelRuntime", "Param", "Served", "serve_model"]

EMPTY_PAUSE = 0.05  # the server holds the question a few seconds when the queue is empty: ask again at once


class ModelRuntime:
    """The contract. A subclass says which model and which versions it serves, and writes `predict`."""

    name: ClassVar[str]  # `owner/name`: the model
    runtime_name: ClassVar[str] = ""  # how it is called among the runtimes of the model (by default: class and machine)
    versions: ClassVar[Sequence[int | str]] = ("latest",)  # numbers of the model, or `latest`
    max_calls: ClassVar[int] = 1  # the most calls it takes at once (each in a thread of its own)
    max_input_bytes: ClassVar[int | None] = None  # the largest input it takes
    code_version: ClassVar[str] = ""  # the version of its own code, not of the model
    # What it runs on: `{"kind": "gpu", "memory_gb": 64, "gpus": 1, "gpu_memory_gb": 24}`. Empty: this machine.
    hardware: ClassVar[dict[str, Any]] = {}

    _lock: ClassVar[threading.Lock] = threading.Lock()

    def setup(self) -> None:
        """Called once, before it registers: what it needs, so it is not "online" while it is not ready."""

    def load(self, version: int, directory: Path) -> None:
        """Optional. Called once for each version it serves, the first time a call for it arrives, with the files of
        that version downloaded (resumed, checked) under `directory`. A program that writes it needs the weights from
        the platform; one that does not never downloads anything."""
        raise NotImplementedError

    def predict(self, version: int, inputs: Any, params: dict[str, Any]) -> Any:
        """One call: `inputs` follow the input of the contract of `version`, `params` are what the call set (the
        defaults of the contract completing them). Gives the output of the contract. May be a coroutine function.
        What it raises fails this call with the reason; the others go on."""
        raise NotImplementedError("A runtime writes predict(version, inputs, params)")

    # ---- what it says it is

    def needs_files(self) -> bool:
        return type(self).load is not ModelRuntime.load

    def _has(self, version: int) -> bool:
        return version in self.__dict__.get("_loaded", ())

    def address(self) -> tuple[str, str]:
        name = getattr(type(self), "name", "")
        owner, _, short = str(name).partition("/")
        if not owner or not short or "/" in short:
            raise ValueError(f"name is `owner/name` (the model it serves), got {name!r}")
        return owner, short

    def registration(self) -> dict[str, Any]:
        """The body of the registration, checked before anything is sent."""
        self.address()
        versions = list(self.versions)
        if not versions or not all(
            v == "latest" or (isinstance(v, int) and not isinstance(v, bool) and v >= 1) for v in versions
        ):
            raise ValueError("versions is numbers of the model (1, 2...) or `latest`")
        if not 1 <= self.max_calls <= 1000:
            raise ValueError("max_calls is between 1 and 1000")
        body: dict[str, Any] = {
            "versions": versions,
            "hardware": dict(self.hardware) or machine(),
            "max_calls": self.max_calls,
            "code_version": self.code_version,
        }
        if self.max_input_bytes is not None:
            body["max_input_bytes"] = self.max_input_bytes
        return body

    # ---- one version at a time, or several

    def ready(self, version: int, fetch: Callable[[int], Path]) -> None:
        """Loads a version the first time a call for it arrives (downloading its files). Calls wait for each other."""
        if not self.needs_files():
            return
        with self._lock:
            loaded: set[int] = self.__dict__.setdefault("_loaded", set())
            if version not in loaded:
                self.load(version, fetch(version))
                loaded.add(version)

    # ---- trying it

    def dry_run(
        self,
        version: int = 1,
        inputs: Any = None,
        *,
        contract: Any = None,
        params: Mapping[str, Any] | None = None,
        directory: str | Path | None = None,
    ) -> Any:
        """Calls `predict` once with no server and checks what it gives, as the platform will. `contract` is the one of
        the version (`model.version(n).contract`, or written by hand: `{"input": [...], "output": {...}}`): without
        `inputs`, an example of its input is made; the answer is checked against its output. `directory` holds the files
        `load` reads, when it is written. Gives the answer; raises `InvalidAnswer` telling every problem. Nothing is
        sent anywhere."""
        spec = contract_of(contract)
        made = check_input(spec, example_input(spec) if inputs is None else inputs)
        if self.needs_files():
            if directory is None:
                raise ValueError("load reads files: give the directory they are in")
            self.load(version, Path(directory))
        answer = run_predict(self, version, made, example_params(spec, params))
        check_answer(spec, answer)
        return answer


def run_predict(runtime: ModelRuntime, version: int, inputs: Any, params: dict[str, Any]) -> Any:
    """`predict`, a coroutine function or not, with an answer that can be sent (JSON)."""
    out = runtime.predict(version, inputs, params)
    if inspect.isawaitable(out):
        out = asyncio.run(_await(out))
    try:
        json.dumps(out, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise InvalidAnswer([f"The answer is not JSON ({error}): give numbers, texts, lists and objects"]) from error
    return out


async def _await(awaitable: Any) -> Any:
    return await awaitable


# ---- serving


def _answer(runtime: ModelRuntime, client: Client, base: str, call: Call, served: Served, lock: threading.Lock) -> None:
    """One call, from the files of its version to the answer. A failure of `predict` is told with its reason; one of
    the server (the lease ended) is not ours to tell."""

    def fetch(version: int) -> Path:
        folder = folder_of(client.cache_dir, "/".join(runtime.address()), version)
        client.models.get("/".join(runtime.address())).download(folder, version=version)
        return folder

    def count(what: str) -> None:
        with lock:
            setattr(served, what, getattr(served, what) + 1)
            if what == "done" and call.version not in served.versions:
                served.versions.append(call.version)

    try:
        runtime.ready(call.version, fetch)
        output = run_predict(runtime, call.version, call.input, call.params)
    except Exception as error:  # noqa: BLE001 - what a model raises is not ours to know: the call fails, it goes on
        log.exception("predict raised, the call fails")
        reason, failed = fail_reason(error), True
    else:
        reason, failed = "", False
    try:
        if failed:
            client.json("POST", f"{base}/calls/{call.id}/fail", json={"error": reason}, retry=True)
            count("failed")
        else:
            client.json("POST", f"{base}/calls/{call.id}/result", json={"output": output}, retry=True)
            count("done")
    except errors.NotFound:  # answered already, or taken back when the lease ended
        log.warning("call %s is no longer ours", call.id)
        count("lost")
    except errors.Invalid as error:  # the answer does not follow the contract: the platform failed the call itself
        log.error("the answer of call %s was refused: %s", call.id, error)
        count("failed")
    except (errors.ConnectionFailed, errors.ApiError) as error:
        log.warning("could not answer call %s: %s", call.id, error)
        count("lost")


def serve_model(
    runtime: ModelRuntime,
    client: Client | None = None,
    *,
    poll_every: float = 2.0,
    heartbeat_every: float = 30.0,
    stop: threading.Event | None = None,
    signals: bool = True,
    max_answers: int | None = None,
) -> Served:
    """Runs the runtime until it is stopped (a signal, `stop.set()`, or `max_answers` calls). It registers, sends a
    heartbeat (which renews the leases of the calls it holds), asks for calls (the server holds the question a few
    seconds when there is none), calls `predict` for each in a thread of its own (`max_calls` at once), sends the
    answers and asks again. A call that raises fails with the reason; a server that is busy or away is waited for,
    `poll_every` seconds at first. It leaves the registry when it ends.

    Without a client, `Client()` reads `MYHUG_URL` and `MYHUG_TOKEN`."""
    body = runtime.registration()
    owner, name = runtime.address()
    base = f"/api/models/{owner}/{name}/runtimes/{_runtime_id(runtime)}"
    own = client is None
    client = client or Client()
    stop = stop or threading.Event()
    restore = _signals(stop) if signals else (lambda: None)
    served = Served()
    lock = threading.Lock()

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

    def handled() -> int:
        return served.done + served.failed + served.lost

    pool = ThreadPoolExecutor(max_workers=runtime.max_calls, thread_name_prefix="myhug-predict")
    try:
        runtime.setup()
        register()
        log.info("%s/%s is registered as %s", owner, name, _runtime_id(runtime))
        threading.Thread(target=beat, name="myhug-heartbeat", daemon=True).start()
        failed = 0
        while not stop.is_set() and (max_answers is None or handled() < max_answers):
            try:
                calls = parse_calls(client.json("POST", f"{base}/calls/claim"))
                failed = 0
                if not calls:
                    stop.wait(EMPTY_PAUSE)
                    continue
                for done in [pool.submit(_answer, runtime, client, base, c, served, lock) for c in calls]:
                    done.result()
            except errors.Conflict:  # it had left: register again
                register()
            except (errors.ConnectionFailed, errors.ServerError, errors.RateLimited) as error:
                log.warning("the server is not answering (%s): waiting", error)
                stop.wait(_wait_of(failed, poll_every))
                failed += 1
    finally:
        stop.set()
        pool.shutdown(wait=True)
        restore()
        _try(lambda: client.json("DELETE", base), "leave")
        if own:
            client.close()
    return served


def _runtime_id(runtime: ModelRuntime) -> str:
    """The name under which it registers: its own, or one made of its class and this machine so that two programs do not
    replace each other."""
    if runtime.runtime_name:
        return runtime.runtime_name
    return f"{type(runtime).__name__.lower()}-{socket.gethostname()}".replace("/", "-")[:100]
