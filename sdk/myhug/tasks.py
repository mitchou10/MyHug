"""A task of annotation and the runs of a model on it: open a run, send what a model proposes, read the decisions.

The platform runs no model. A program that does sends what the model said, row by row, to a run; people then
validate, correct or reject each proposal in the annotation space, and `task.stats()` tells which version to trust."""

from collections.abc import Iterable, Iterator
from typing import Any

from myhug._models import BatchOut, RunOut, StatsOut, TaskOut
from myhug.client import Client

BATCH_SIZE = 1000  # the server takes up to 2000 in a call


def proposal_item(item: dict[str, Any], labels: dict[str, str]) -> dict[str, Any]:
    """A proposal as the API takes it. Written short: `{"split": "train", "row_index": 3, "label": "pos"}` for a label
    by its name, `"value": 4.5` for a number; for the other tasks give `"payload"` as the API defines it."""
    known = {"split", "row_index", "confidence", "payload", "label", "value"}
    if extra := set(item) - known:
        raise ValueError(f"A proposal has: {', '.join(sorted(known))}. Not: {', '.join(sorted(extra))}")
    payload = dict(item.get("payload") or {})
    if "label" in item:
        if item["label"] not in labels:
            raise ValueError(f"The task has no label {item['label']!r}: its labels are {', '.join(labels) or 'none'}")
        payload["label_id"] = labels[item["label"]]
    if "value" in item:
        payload["value"] = item["value"]
    body: dict[str, Any] = {"split": item["split"], "row_index": item["row_index"], "payload": payload}
    if item.get("confidence") is not None:
        body["confidence"] = item["confidence"]
    return body


def batches(items: Iterable[dict[str, Any]], size: int) -> Iterator[list[dict[str, Any]]]:
    batch: list[dict[str, Any]] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


class Sent:
    """What a call to `send_proposals` came to, over all its batches."""

    def __init__(self) -> None:
        self.created = 0
        self.replaced = 0
        self.skipped = 0
        self.rejected: list[tuple[int, str]] = []  # (place in everything sent, why)

    def add(self, done: BatchOut, offset: int) -> None:
        self.created += done.created
        self.replaced += done.replaced
        self.skipped += done.skipped
        self.rejected.extend((offset + r.index, r.message) for r in done.rejected)

    def __repr__(self) -> str:
        kept = f"created={self.created}, replaced={self.replaced}, skipped={self.skipped}"
        return f"Sent({kept}, rejected={len(self.rejected)})"


class Tasks:
    """`client.tasks`: the tasks of annotation I can see."""

    def __init__(self, client: Client) -> None:
        self._client = client

    def get(self, task_id: str) -> "Task":
        return Task(self._client, TaskOut.model_validate(self._client.json("GET", f"/api/tasks/{task_id}")))

    def of(self, dataset: str) -> list["Task"]:
        """The tasks of a dataset (`owner/name`)."""
        found = self._client.json("GET", f"/api/datasets/{dataset}/tasks")
        return [Task(self._client, TaskOut.model_validate(t)) for t in found]


class Task:
    def __init__(self, client: Client, info: TaskOut) -> None:
        self._client = client
        self.info = info

    def __repr__(self) -> str:
        return f"Task({self.info.name!r}, {self.info.type!r})"

    @property
    def id(self) -> str:
        return str(self.info.id)

    @property
    def labels(self) -> dict[str, str]:
        """The labels of the task: their name, and their id."""
        return {label.name: str(label.id) for label in self.info.labels}

    def runs(self) -> list["Run"]:
        found = self._client.json("GET", f"/api/tasks/{self.id}/preannotations")
        return [Run(self._client, self, RunOut.model_validate(r)) for r in found]

    def run(self, run_id: str) -> "Run":
        return Run(self._client, self, RunOut.model_validate(self._client.json("GET", f"/api/preannotations/{run_id}")))

    def start_run(
        self, model: str, version: str = "", *, expected: int | None = None, params: dict[str, Any] | None = None
    ) -> "Run":
        """Opens a run for a model and its version (the statistics are told by version). Only the people who can edit
        the dataset."""
        body = {"model": model, "version": version, "expected": expected, "params": params or {}}
        info = self._client.json("POST", f"/api/tasks/{self.id}/preannotations", json=body)
        return Run(self._client, self, RunOut.model_validate(info))

    def give(
        self,
        preannotator: str,
        *,
        params: dict[str, Any] | None = None,
        selection: str = "unannotated",
        size: int | None = None,
        seed: int | None = None,
    ) -> "Run":
        """Gives the task to a preannotator that is there (`owner/name`): it takes the rows itself and sends its
        proposals. `selection`: `unannotated` (default), `all` or `sample` (with `size`, and `seed` to draw the same
        rows again). Only the people who can edit the dataset; one such run at a time for a task."""
        body = {
            "preannotator": preannotator,
            "params": params or {},
            "selection": {"mode": selection, "size": size, "seed": seed},
        }
        info = self._client.json("POST", f"/api/tasks/{self.id}/preannotations", json=body)
        return Run(self._client, self, RunOut.model_validate(info))

    def stats(self) -> StatsOut:
        """What people decided of each version of a model: kept as it was, corrected (and by how much), rejected."""
        return StatsOut.model_validate(self._client.json("GET", f"/api/tasks/{self.id}/preannotations/stats"))


class Run:
    def __init__(self, client: Client, task: Task, info: RunOut) -> None:
        self._client = client
        self.task = task
        self.info = info

    def __repr__(self) -> str:
        return f"Run({self.info.model!r} {self.info.version!r}, {self.info.status})"

    @property
    def id(self) -> str:
        return str(self.info.id)

    def send_proposals(self, proposals: Iterable[dict[str, Any]], *, batch_size: int = BATCH_SIZE) -> Sent:
        """Sends what the model said, in batches. Sending a row again replaces what this run said of it, so a call that
        failed halfway is made again as it was. Rows somebody already decided on are left as they are (`skipped`), and
        an invalid proposal is told in `rejected` while the others are kept."""
        if not 1 <= batch_size <= 2000:
            raise ValueError("A batch has between 1 and 2000 proposals")
        labels = self.task.labels
        sent = Sent()
        offset = 0
        for batch in batches((proposal_item(p, labels) for p in proposals), batch_size):
            done = self._client.json("POST", f"/api/preannotations/{self.id}/proposals", json={"items": batch})
            sent.add(BatchOut.model_validate(done), offset)
            offset += len(batch)
        return sent

    def _move(self, status: str) -> "Run":
        self.info = RunOut.model_validate(
            self._client.json("PATCH", f"/api/preannotations/{self.id}", json={"status": status})
        )
        return self

    def stop(self) -> "Run":
        return self._move("stopped")

    def resume(self) -> "Run":
        return self._move("running")

    def finish(self) -> "Run":
        """Says the model is done: the run takes no more proposals, and what it sent stays."""
        return self._move("done")

    def refresh(self) -> "Run":
        """Reads the run again: how many proposals it holds, and what people decided of them."""
        self.info = RunOut.model_validate(self._client.json("GET", f"/api/preannotations/{self.id}"))
        return self

    def delete(self) -> None:
        """Deletes the run and its proposals. The answers, the decisions and the statistics stay."""
        self._client.json("DELETE", f"/api/preannotations/{self.id}")
