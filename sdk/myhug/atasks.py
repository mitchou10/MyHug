"""The same as `tasks.py`, for asyncio."""

from collections.abc import Iterable
from typing import Any

from myhug._models import BatchOut, RunOut, StatsOut, TaskOut
from myhug.aclient import AsyncClient
from myhug.tasks import BATCH_SIZE, Sent, batches, proposal_item


class AsyncTasks:
    def __init__(self, client: AsyncClient) -> None:
        self._client = client

    async def get(self, task_id: str) -> "AsyncTask":
        return AsyncTask(self._client, TaskOut.model_validate(await self._client.json("GET", f"/api/tasks/{task_id}")))

    async def of(self, dataset: str) -> list["AsyncTask"]:
        found = await self._client.json("GET", f"/api/datasets/{dataset}/tasks")
        return [AsyncTask(self._client, TaskOut.model_validate(t)) for t in found]


class AsyncTask:
    def __init__(self, client: AsyncClient, info: TaskOut) -> None:
        self._client = client
        self.info = info

    def __repr__(self) -> str:
        return f"AsyncTask({self.info.name!r}, {self.info.type!r})"

    @property
    def id(self) -> str:
        return str(self.info.id)

    @property
    def labels(self) -> dict[str, str]:
        return {label.name: str(label.id) for label in self.info.labels}

    async def runs(self) -> list["AsyncRun"]:
        found = await self._client.json("GET", f"/api/tasks/{self.id}/preannotations")
        return [AsyncRun(self._client, self, RunOut.model_validate(r)) for r in found]

    async def run(self, run_id: str) -> "AsyncRun":
        info = await self._client.json("GET", f"/api/preannotations/{run_id}")
        return AsyncRun(self._client, self, RunOut.model_validate(info))

    async def start_run(
        self, model: str, version: str = "", *, expected: int | None = None, params: dict[str, Any] | None = None
    ) -> "AsyncRun":
        body = {"model": model, "version": version, "expected": expected, "params": params or {}}
        info = await self._client.json("POST", f"/api/tasks/{self.id}/preannotations", json=body)
        return AsyncRun(self._client, self, RunOut.model_validate(info))

    async def give(
        self,
        preannotator: str,
        *,
        params: dict[str, Any] | None = None,
        selection: str = "unannotated",
        size: int | None = None,
        seed: int | None = None,
    ) -> "AsyncRun":
        """Gives the task to a preannotator that is there (`owner/name`): it takes the rows itself and sends its
        proposals. `selection`: `unannotated` (default), `all` or `sample` (with `size`, and `seed` to draw the same
        rows again). Only the people who can edit the dataset; one such run at a time for a task."""
        body = {
            "preannotator": preannotator,
            "params": params or {},
            "selection": {"mode": selection, "size": size, "seed": seed},
        }
        info = await self._client.json("POST", f"/api/tasks/{self.id}/preannotations", json=body)
        return AsyncRun(self._client, self, RunOut.model_validate(info))

    async def stats(self) -> StatsOut:
        return StatsOut.model_validate(await self._client.json("GET", f"/api/tasks/{self.id}/preannotations/stats"))


class AsyncRun:
    def __init__(self, client: AsyncClient, task: AsyncTask, info: RunOut) -> None:
        self._client = client
        self.task = task
        self.info = info

    def __repr__(self) -> str:
        return f"AsyncRun({self.info.model!r} {self.info.version!r}, {self.info.status})"

    @property
    def id(self) -> str:
        return str(self.info.id)

    async def send_proposals(self, proposals: Iterable[dict[str, Any]], *, batch_size: int = BATCH_SIZE) -> Sent:
        if not 1 <= batch_size <= 2000:
            raise ValueError("A batch has between 1 and 2000 proposals")
        labels = self.task.labels
        sent = Sent()
        offset = 0
        for batch in batches((proposal_item(p, labels) for p in proposals), batch_size):
            done = await self._client.json("POST", f"/api/preannotations/{self.id}/proposals", json={"items": batch})
            sent.add(BatchOut.model_validate(done), offset)
            offset += len(batch)
        return sent

    async def _move(self, status: str) -> "AsyncRun":
        info = await self._client.json("PATCH", f"/api/preannotations/{self.id}", json={"status": status})
        self.info = RunOut.model_validate(info)
        return self

    async def stop(self) -> "AsyncRun":
        return await self._move("stopped")

    async def resume(self) -> "AsyncRun":
        return await self._move("running")

    async def finish(self) -> "AsyncRun":
        return await self._move("done")

    async def refresh(self) -> "AsyncRun":
        self.info = RunOut.model_validate(await self._client.json("GET", f"/api/preannotations/{self.id}"))
        return self

    async def delete(self) -> None:
        await self._client.json("DELETE", f"/api/preannotations/{self.id}")
