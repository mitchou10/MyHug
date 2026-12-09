"""The same as `serve`, for asyncio: `await aserve(Mood())`. `train` is run in a thread (it is plain code that may take
hours), so that the heartbeat goes on while it works; `job.report` reaches the server from that thread."""

import asyncio
import logging
import shutil
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from myhug import errors
from myhug._served import companion, folder_of
from myhug._trainer import (
    Claim,
    Job,
    Measure,
    Rows,
    Served,
    Stopped,
    fail_reason,
    finish,
    parse_claim,
    result_body,
)
from myhug._transfer import ATTEMPTS, LocalFile, read_part
from myhug.aclient import AsyncClient
from myhug.apreannotator import _signals, _sleep, _try
from myhug.apreannotator import aserve as aserve_preannotator
from myhug.errors import ConnectionFailed, UploadError
from myhug.preannotator import _wait_of
from myhug.trainer import Trainer

log = logging.getLogger("myhug.trainer")

__all__ = ["aserve"]


async def _download(client: AsyncClient, url: str, to: Path) -> Path:
    response = await client.storage("GET", url)
    if not response.is_success:
        raise UploadError(f"The rows could not be read from the storage (HTTP {response.status_code})")
    await asyncio.to_thread(to.write_bytes, response.content)
    return to


async def _send_files(
    client: AsyncClient, base: str, job: Claim, files: list[LocalFile], message: str, code: dict | None
) -> None:
    body: dict[str, Any] = {
        "lease": job.lease,
        "files": [{"path": f.path, "size": f.size, "content_type": f.content_type} for f in files],
        "message": message,
    }
    if code:
        body["code"] = code
    upload = await client.json("POST", f"{base}/jobs/{job.id}/result/files", json=body)
    by_path = {f.path: f for f in files}
    for entry in upload["files"]:
        if entry["already_stored"]:
            continue
        for number in range(1, entry["parts_count"] + 1):
            data = await asyncio.to_thread(read_part, by_path[entry["path"]], entry, number)
            for attempt in range(ATTEMPTS):
                signed = await client.json(
                    "POST",
                    f"{base}/jobs/{job.id}/result/parts",
                    json={"lease": job.lease, "file_id": entry["id"], "numbers": [number]},
                    retry=True,
                )
                try:
                    if (await client.storage("PUT", signed["parts"][0]["url"], content=data)).is_success:
                        break
                except ConnectionFailed:
                    pass
                await client._sleep(client._retry.wait(attempt))
            else:
                raise UploadError(f"The part {number} of {entry['path']} did not reach the storage")


async def _fail(client: AsyncClient, base: str, job: Claim, reason: str) -> None:
    await _try(client.json("POST", f"{base}/jobs/{job.id}/fail", json={"lease": job.lease, "reason": reason}), "fail")


async def _run(
    trainer: Trainer,
    client: AsyncClient,
    base: str,
    job: Claim,
    stops: dict[str, threading.Event],
    served: Served,
    energy: bool,
) -> None:
    loop = asyncio.get_running_loop()
    folder = Path(tempfile.mkdtemp(prefix="myhug-training-"))
    event = stops.setdefault(job.id, threading.Event())
    try:
        train = Rows(await _download(client, job.train["url"], folder / "train.jsonl"), job.train.get("rows", 0))
        held = Rows(
            await _download(client, job.held_out["url"], folder / "held_out.jsonl"), job.held_out.get("rows", 0)
        )

        def send(body: dict[str, Any]) -> bool:
            """Called from the thread that trains: the call is made by the loop, and waited for here."""
            call = client.json("POST", f"{base}/jobs/{job.id}/progress", json={"lease": job.lease, **body})
            try:
                return bool(asyncio.run_coroutine_threadsafe(call, loop).result()["stop"])
            except (errors.ConnectionFailed, errors.ServerError, errors.RateLimited) as error:
                log.warning("could not say how it goes (%s): going on", error)
                return False

        work = Job(job.task, job.params, train, held, id=job.id, send=send, stop=event)

        def run() -> Any:
            with Measure(energy) as measure:
                produced = trainer.train(work)
            if work.stopped:
                raise Stopped
            return produced, measure

        try:
            produced, measure = await asyncio.to_thread(run)
            artifact, files, predictions = await asyncio.to_thread(finish, work, produced)
            await _send_files(client, base, job, files, artifact.message, artifact.code)
            made = await client.json(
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
        except errors.ApiError as error:
            await _fail(client, base, job, f"The platform refused the result: {error}")
            served.failed += 1
        except Exception as error:  # noqa: BLE001 - what a training raises is not ours to know: the job fails, it goes on
            log.exception("train raised, the job fails")
            await _fail(client, base, job, fail_reason(error))
            served.failed += 1
    except errors.Conflict:
        log.warning("job %s is no longer ours", job.id)
        served.lost += 1
    finally:
        stops.pop(job.id, None)
        shutil.rmtree(folder, ignore_errors=True)


def _side(
    trainer: Trainer, client: AsyncClient, poll_every: float, heartbeat_every: float, stop: asyncio.Event
) -> "asyncio.Task[Any] | None":
    """The preannotator of a trainer that can serve what it made, as a task until `stop`. The model is loaded in a
    thread (`predict` runs in one), which asks this loop to download the files."""
    if not trainer.serves_models():
        return None
    loop = asyncio.get_running_loop()

    async def download(address: str, version: int) -> Path:
        folder = folder_of(client.cache_dir, address, version)
        await (await client.models.get(address)).download(folder, version=version)
        return folder

    def fetch(address: str, version: int) -> Path:
        return asyncio.run_coroutine_threadsafe(download(address, version), loop).result()

    return asyncio.create_task(
        aserve_preannotator(
            companion(trainer, fetch),
            client,
            poll_every=poll_every,
            heartbeat_every=heartbeat_every,
            stop=stop,
            signals=False,
        )
    )


async def aserve(
    trainer: Trainer,
    client: AsyncClient | None = None,
    *,
    poll_every: float = 2.0,
    heartbeat_every: float = 30.0,
    stop: asyncio.Event | None = None,
    signals: bool = True,
    max_jobs: int | None = None,
    energy: bool = True,
) -> Served:
    """What `serve` does, with the asyncio client. Stops on a signal, `stop.set()` or after `max_jobs` jobs."""
    body = trainer.registration()
    owner, name = trainer.address()
    base = f"/api/trainers/{owner}/{name}"
    own = client is None
    client = client or AsyncClient()
    stop = stop or asyncio.Event()
    restore: Callable[[], None] = _signals(stop) if signals else (lambda: None)
    served = Served()
    stops: dict[str, threading.Event] = {}

    async def register() -> None:
        await client.json("PUT", base, json=body)

    async def beat() -> None:
        while True:
            await _sleep(stop, heartbeat_every)
            if stop.is_set():
                return
            try:
                for job_id in (await client.json("POST", f"{base}/heartbeat"))["stop"]:
                    if job_id in stops:
                        stops[job_id].set()
            except errors.Conflict:
                await _try(register(), "register again")
            except (errors.ConnectionFailed, errors.ApiError) as error:
                log.warning("heartbeat failed: %s", error)

    heart: asyncio.Task[None] | None = None
    side: asyncio.Task[Any] | None = None
    try:
        await asyncio.to_thread(trainer.setup)
        await register()
        log.info("%s/%s is registered", owner, name)
        heart = asyncio.create_task(beat())
        side = _side(trainer, client, poll_every, heartbeat_every, stop)
        failed = 0
        while not stop.is_set() and (
            max_jobs is None or served.done + served.failed + served.stopped + served.lost < max_jobs
        ):
            try:
                job = parse_claim(await client.json("POST", f"{base}/claim"))
                failed = 0
                if job is None:
                    await _sleep(stop, poll_every)
                    continue
                await _run(trainer, client, base, job, stops, served, energy)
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
        if side is not None:
            await side
        await _try(client.json("DELETE", base), "leave")
        if own:
            await client.aclose()
    return served
