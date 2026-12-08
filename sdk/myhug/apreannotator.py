"""The same as `serve`, for asyncio: `await aserve(Mood())`. `predict` may be a coroutine function; a plain function is
run in a thread, so that the heartbeat goes on while it works."""

import asyncio
import inspect
import logging
import signal
from collections.abc import Callable
from typing import Any

from myhug import errors
from myhug._preannotator import (
    Batch,
    Call,
    InvalidResult,
    Served,
    answer_of,
    checked,
    failing,
    parse_call,
    parse_claim,
    results_body,
)
from myhug.aclient import AsyncClient
from myhug.preannotator import Preannotator, _wait_of

log = logging.getLogger("myhug.preannotator")

__all__ = ["aserve"]


async def _predict(predict: Callable[..., Any], task: Any, items: Any) -> Any:
    if inspect.iscoroutinefunction(predict):
        return await predict(task, items)
    out = await asyncio.to_thread(predict, task, items)
    return await out if inspect.isawaitable(out) else out


def _signals(stop: asyncio.Event) -> Callable[[], None]:
    loop = asyncio.get_running_loop()
    added: list[int] = []
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
            added.append(sig)
        except (NotImplementedError, RuntimeError):  # not the main thread, or not a system that has them
            pass

    def restore() -> None:
        for sig in added:
            loop.remove_signal_handler(sig)

    return restore


async def _sleep(stop: asyncio.Event, seconds: float) -> None:
    try:
        await asyncio.wait_for(stop.wait(), seconds)
    except TimeoutError:
        pass


async def aserve(
    preannotator: Preannotator,
    client: AsyncClient | None = None,
    *,
    poll_every: float = 2.0,
    heartbeat_every: float = 30.0,
    stop: asyncio.Event | None = None,
    signals: bool = True,
    max_batches: int | None = None,
) -> Served:
    """What `serve` does, with the asyncio client. Stops on a signal, `stop.set()` or after `max_batches` batches."""
    body = preannotator.registration()
    owner, name = preannotator.address()
    base = f"/api/preannotators/{owner}/{name}"
    own = client is None
    client = client or AsyncClient()
    stop = stop or asyncio.Event()
    restore = _signals(stop) if signals else (lambda: None)
    served = Served()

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

    async def calls() -> None:
        failed = 0
        while not stop.is_set():
            try:
                call = parse_call(await client.json("POST", f"{base}/calls/claim"))
                failed = 0
                if call is not None:
                    await _answer_call(preannotator, client, base, call)
                await asyncio.sleep(0)  # the server holds the question; this keeps the loop free if it does not
            except errors.Conflict:
                await _try(register(), "register again")
                await _sleep(stop, poll_every)
            except (errors.ConnectionFailed, errors.ServerError, errors.RateLimited) as error:
                log.warning("the server is not answering to the calls (%s): waiting", error)
                await _sleep(stop, _wait_of(failed, poll_every))
                failed += 1

    heart: asyncio.Task[None] | None = None
    answering: asyncio.Task[None] | None = None
    try:
        await asyncio.to_thread(preannotator.setup)
        await register()
        log.info("%s/%s is registered", owner, name)
        heart = asyncio.create_task(beat())
        if preannotator.interactive:
            answering = asyncio.create_task(calls())
        failed = 0
        while not stop.is_set() and (max_batches is None or served.batches + served.lost < max_batches):
            try:
                batch = parse_claim(await client.json("POST", f"{base}/claim", json={}))
                failed = 0
                if batch is None:
                    await _sleep(stop, poll_every)
                    continue
                await _work(preannotator, client, base, batch, served)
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
        if answering is not None:
            answering.cancel()
            await asyncio.gather(answering, return_exceptions=True)
        await _try(client.json("DELETE", base), "leave")
        if own:
            await client.aclose()
    return served


async def _answer_call(preannotator: Preannotator, client: AsyncClient, base: str, call: Call) -> None:
    try:
        outline = await asyncio.to_thread(preannotator.outline, call.task, call.image, call.prompt)
        if inspect.isawaitable(outline):
            outline = await outline
        body = answer_of(outline)
    except Exception as error:  # noqa: BLE001 - what the model raises is not ours to know: the person is told
        log.exception("outline raised")
        body = {"error": f"The model failed: {type(error).__name__}"}
    try:
        await client.json("POST", f"{base}/calls/{call.id}/answer", json=body)
    except errors.Conflict:
        log.info("the person stopped waiting for call %s", call.id)
    except (errors.ConnectionFailed, errors.ApiError) as error:
        log.warning("could not answer call %s: %s", call.id, error)


async def _try(action: Any, what: str) -> None:
    try:
        await action
    except (errors.ConnectionFailed, errors.ApiError) as error:
        log.warning("could not %s: %s", what, error)


async def _work(preannotator: Preannotator, client: AsyncClient, base: str, batch: Batch, served: Served) -> None:
    try:
        results, problems = checked(
            batch.task, batch.items, await _predict(preannotator.predict, batch.task, batch.items)
        )
        for problem in problems:
            log.warning("an item fails: %s", problem)
    except InvalidResult as error:
        log.error("the results are not valid, the batch fails: %s", error)
        results = failing(batch.items, error)
    except Exception as error:  # noqa: BLE001 - what the model raises is not ours to know: the batch fails, it goes on
        log.exception("predict raised, the batch fails")
        results = failing(batch.items, error)
    try:
        await client.json("POST", f"{base}/results", json=results_body(batch.lease, batch.items, results), retry=True)
    except errors.Conflict:
        log.warning("the results of a batch were not wanted any more")
        served.lost += 1
        return
    served.add(results)
