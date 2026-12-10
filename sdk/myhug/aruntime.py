"""The same as `serve_model`, for asyncio: `await aserve_model(Mood())`. `predict` and `load` run in threads (they are
plain code that may take long), so that the heartbeat goes on while they work."""

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from myhug import errors
from myhug._runtime import Call, Served, fail_reason, parse_calls
from myhug._served import folder_of
from myhug.aclient import AsyncClient
from myhug.apreannotator import _signals, _sleep, _try
from myhug.preannotator import _wait_of
from myhug.runtime import EMPTY_PAUSE, ModelRuntime, _runtime_id, run_predict

log = logging.getLogger("myhug.runtime")

__all__ = ["aserve_model"]


async def _answer(
    runtime: ModelRuntime, client: AsyncClient, base: str, call: Call, served: Served, loading: asyncio.Lock
) -> None:
    address = "/".join(runtime.address())

    async def download(version: int) -> Path:
        folder = folder_of(client.cache_dir, address, version)
        await (await client.models.get(address)).download(folder, version=version)
        return folder

    def count(what: str) -> None:
        setattr(served, what, getattr(served, what) + 1)
        if what == "done" and call.version not in served.versions:
            served.versions.append(call.version)

    def run() -> Any:
        return run_predict(runtime, call.version, call.input, call.params)

    try:
        if runtime.needs_files() and not runtime._has(call.version):
            async with loading:  # one version is loaded at a time; the others wait for it
                if not runtime._has(call.version):
                    folder = await download(call.version)
                    await asyncio.to_thread(runtime.ready, call.version, lambda _: folder)
        output = await asyncio.to_thread(run)
    except Exception as error:  # noqa: BLE001 - what a model raises is not ours to know: the call fails, it goes on
        log.exception("predict raised, the call fails")
        path, body = "fail", {"error": fail_reason(error)}
    else:
        path, body = "result", {"output": output}
    try:
        await client.json("POST", f"{base}/calls/{call.id}/{path}", json=body, retry=True)
        count("failed" if path == "fail" else "done")
    except errors.NotFound:  # answered already, or taken back when the lease ended
        log.warning("call %s is no longer ours", call.id)
        count("lost")
    except errors.Invalid as error:  # the answer does not follow the contract: the platform failed the call itself
        log.error("the answer of call %s was refused: %s", call.id, error)
        count("failed")
    except (errors.ConnectionFailed, errors.ApiError) as error:
        log.warning("could not answer call %s: %s", call.id, error)
        count("lost")


async def aserve_model(
    runtime: ModelRuntime,
    client: AsyncClient | None = None,
    *,
    poll_every: float = 2.0,
    heartbeat_every: float = 30.0,
    stop: asyncio.Event | None = None,
    signals: bool = True,
    max_answers: int | None = None,
) -> Served:
    """What `serve_model` does, with the asyncio client. The calls of a batch are answered at once, `max_calls` at
    most. Stops on a signal, `stop.set()` or after `max_answers` calls."""
    body = runtime.registration()
    owner, name = runtime.address()
    base = f"/api/models/{owner}/{name}/runtimes/{_runtime_id(runtime)}"
    own = client is None
    client = client or AsyncClient()
    stop = stop or asyncio.Event()
    restore: Callable[[], None] = _signals(stop) if signals else (lambda: None)
    served = Served()
    loading = asyncio.Lock()

    async def register() -> None:
        await client.json("PUT", base, json=body)

    async def beat() -> None:
        while True:
            await _sleep(stop, heartbeat_every)
            if stop.is_set():
                return
            try:
                await client.json("POST", f"{base}/heartbeat")
            except errors.Conflict:
                await _try(register(), "register again")
            except (errors.ConnectionFailed, errors.ApiError) as error:
                log.warning("heartbeat failed: %s", error)

    def handled() -> int:
        return served.done + served.failed + served.lost

    heart: asyncio.Task[None] | None = None
    try:
        await asyncio.to_thread(runtime.setup)
        await register()
        log.info("%s/%s is registered as %s", owner, name, _runtime_id(runtime))
        heart = asyncio.create_task(beat())
        failed = 0
        while not stop.is_set() and (max_answers is None or handled() < max_answers):
            try:
                calls = parse_calls(await client.json("POST", f"{base}/calls/claim"))
                failed = 0
                if not calls:
                    await _sleep(stop, EMPTY_PAUSE)
                    continue
                await asyncio.gather(*(_answer(runtime, client, base, c, served, loading) for c in calls))
            except errors.Conflict:
                await register()
            except (errors.ConnectionFailed, errors.ServerError, errors.RateLimited) as error:
                log.warning("the server is not answering (%s): waiting", error)
                await _sleep(stop, _wait_of(failed, poll_every))
                failed += 1
    finally:
        stop.set()
        restore()
        if heart is not None:
            await heart
        await _try(client.json("DELETE", base), "leave")
        if own:
            await client.aclose()
    return served
