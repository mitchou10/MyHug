"""The tasks of annotation and their runs, in memory: the rules the SDK relies on (a run takes batches while it runs,
a row sent again is replaced, a batch is at most 2000, an invalid proposal is told and the others are kept)."""

import re
import time
import uuid
from typing import Any

import httpx2

NOW = "2026-12-07T10:00:00Z"
ROUTE = re.compile(r"^/api/(tasks|preannotations|datasets)/(.+)$")
PREANNOTATOR = re.compile(
    r"^/api/preannotators/([^/]+)/([^/]+)(?:/(heartbeat|claim|results|calls/claim|calls/[^/]+/answer))?$"
)


class FakeAnnotation:
    def __init__(self) -> None:
        self.tasks: dict[str, dict[str, Any]] = {}
        self.runs: dict[str, dict[str, Any]] = {}
        self.proposals: dict[str, dict[tuple[str, int], dict[str, Any]]] = {}  # run id -> (split, row) -> proposal
        self.batches: list[int] = []  # the size of each batch received
        self.decided: dict[tuple[str, int], str] = {}  # (run id, row) -> a decision was made: the row no longer changes
        self.stats: list[dict[str, Any]] = []
        # The preannotators: what they said, how many times they said they were there, and the work they are given
        self.registry: dict[str, dict[str, Any]] = {}
        self.heartbeats = 0
        self.work: list[dict[str, Any]] = []  # rows still to give (`split`, `row_index`, `text`)
        self.work_task: dict[str, Any] | None = None
        self.leases: dict[str, list[dict[str, Any]]] = {}
        self.results: list[dict[str, Any]] = []  # the bodies received by `results`
        self.params: dict[str, Any] = {}
        self.calls: list[dict[str, Any]] = []  # interactive calls still to give
        self.answers: dict[str, dict[str, Any]] = {}  # call id -> what was answered

    def add_task(
        self,
        dataset: str = "ada/reviews",
        name: str = "Sentiment",
        labels: tuple[str, ...] = ("pos", "neg"),
        type: str = "classification",
        config: dict | None = None,
    ) -> dict:
        task = {
            "id": str(uuid.uuid4()),
            "dataset": dataset,
            "name": name,
            "type": type,
            "status": "open",
            "config": config if config is not None else {"text_column": "text"},
            "labels": [
                {
                    "id": str(uuid.uuid4()),
                    "name": n,
                    "description": "",
                    "position": i,
                    "kind": "entity",
                    "value_type": "text",
                    "formats": [],
                    "examples": [],
                }
                for i, n in enumerate(labels)
            ],
            "created_by_username": "ada",
            "created_at": NOW,
            "can_edit": True,
            "can_annotate": True,
        }
        self.tasks[task["id"]] = task
        return task

    def give(self, task: dict, texts: list[str], split: str = "train") -> None:
        """Rows of a task for the preannotator to take, in order."""
        self.work_task = task
        self.work += [{"split": split, "row_index": n, "text": text} for n, text in enumerate(texts)]

    def give_images(self, task: dict, images: list[dict], split: str = "train") -> None:
        """Images of a task for the preannotator to take, in order: `{"path", "width", "height"}`."""
        self.work_task = task
        self.work += [
            {
                "split": split,
                "row_index": n,
                "text": None,
                "image": {
                    "path": image["path"],
                    "url": image.get("url", f"https://files.example.com/{image['path']}?signature=x"),
                    "content_type": image.get("content_type", "image/png"),
                    "width": image.get("width"),
                    "height": image.get("height"),
                },
            }
            for n, image in enumerate(images)
        ]

    def preannotator(self, request: httpx2.Request, body: Any, found: re.Match[str]) -> httpx2.Response:
        owner, name, what = found.groups()
        address, method = f"{owner}/{name}", request.method
        known = self.registry.get(address)
        if what is None and method == "PUT":
            self.registry[address] = {"body": body, "left": False}
            return httpx2.Response(200, json={"owner": owner, "name": name, **body})
        if known is None:
            return httpx2.Response(404, json={"detail": "This preannotator does not exist"})
        if what is None and method == "DELETE":
            known["left"] = True
            return httpx2.Response(204)
        if known["left"]:
            return httpx2.Response(409, json={"detail": "This preannotator left: register it again"})
        if what == "heartbeat":
            self.heartbeats += 1
            return httpx2.Response(200, json={"owner": owner, "name": name})
        if what == "claim":
            size = min(known["body"].get("max_batch", 100), body.get("limit") or 2000)
            taken, self.work = self.work[:size], self.work[size:]
            if not taken or self.work_task is None:
                empty = {"lease": None, "run_id": None, "expires_at": None, "task": None}
                return httpx2.Response(200, json={**empty, "labels": [], "params": {}, "items": []})
            lease = str(uuid.uuid4())
            self.leases[lease] = taken
            task = self.work_task
            return httpx2.Response(
                200,
                json={
                    "lease": lease,
                    "run_id": str(uuid.uuid4()),
                    "expires_at": NOW,
                    "task": {"id": task["id"], "type": task["type"], "config": task["config"]},
                    "labels": task["labels"],
                    "params": self.params,
                    "items": [
                        {
                            "split": r["split"],
                            "row_index": r["row_index"],
                            "ref": f"{r['split']}:{r['row_index']}",
                            "text": r["text"],
                            "columns": None,
                            "values": None,
                            "image": r.get("image"),
                        }
                        for r in taken
                    ],
                },
            )
        if what == "calls/claim":
            if not self.calls:
                time.sleep(0.01)
                empty = {"id": None, "expires_at": None, "task": None, "image": None, "prompt": None}
                return httpx2.Response(200, json={**empty, "labels": []})
            return httpx2.Response(200, json=self.calls.pop(0))
        if what and what.startswith("calls/"):
            self.answers[what.split("/")[1]] = body
            return httpx2.Response(204)
        if what == "results":
            if body["lease"] not in self.leases:
                return httpx2.Response(409, json={"detail": "This lease ended"})
            self.results.append(body)
            kept, failed = len(body["proposals"]), len(body["failures"])
            return httpx2.Response(
                200, json={"kept": kept, "skipped": 0, "rejected": [], "failed": failed, "run_status": "running"}
            )
        return httpx2.Response(404, json={"detail": "Not found"})

    def view(self, run: dict) -> dict:
        mine = self.proposals.get(run["id"], {})
        return {**run, "proposals": len(mine), "active": len(mine)}

    def handle(self, request: httpx2.Request, body: Any) -> httpx2.Response | None:
        if listed := PREANNOTATOR.match(request.url.path):
            return self.preannotator(request, body, listed)
        found = ROUTE.match(request.url.path)
        if not found:
            return None
        method, kind, rest = request.method, found.group(1), found.group(2)
        if kind == "datasets":
            address = re.match(r"^([^/]+/[^/]+)/tasks$", rest)
            if not address or method != "GET":
                return None
            return httpx2.Response(200, json=[t for t in self.tasks.values() if t["dataset"] == address.group(1)])
        if kind == "tasks":
            parts = rest.split("/")
            task = self.tasks.get(parts[0])
            if task is None:
                return httpx2.Response(404, json={"detail": "This task does not exist"})
            tail = "/".join(parts[1:])
            if tail == "" and method == "GET":
                return httpx2.Response(200, json=task)
            if tail == "preannotations" and method == "GET":
                return httpx2.Response(
                    200, json=[self.view(r) for r in self.runs.values() if r["task_id"] == task["id"]]
                )
            if tail == "preannotations" and method == "POST":
                if not task["can_edit"]:
                    return httpx2.Response(403, json={"detail": "You cannot do this"})
                run = {
                    "id": str(uuid.uuid4()),
                    "task_id": task["id"],
                    "status": "running",
                    "model": body.get("model") or body["preannotator"].split("/")[1],
                    "version": body.get("version", ""),
                    "expected": body.get("expected"),
                    "params": body["params"],
                    "preannotator": body.get("preannotator"),
                    "selection": body.get("selection"),
                    "started_by_username": "ada",
                    "created_at": NOW,
                    "updated_at": NOW,
                    "accepted": 0,
                    "edited": 0,
                    "rejected": 0,
                    "can_edit": True,
                }
                self.runs[run["id"]] = run
                self.proposals[run["id"]] = {}
                return httpx2.Response(201, json=self.view(run))
            if tail == "preannotations/stats" and method == "GET":
                return httpx2.Response(200, json={"models": self.stats, "mine_only": False})
            return None
        parts = rest.split("/")
        run = self.runs.get(parts[0])
        if run is None:
            return httpx2.Response(404, json={"detail": "This run does not exist"})
        if len(parts) == 1:
            if method == "GET":
                return httpx2.Response(200, json=self.view(run))
            if method == "PATCH":
                run["status"] = body["status"]
                return httpx2.Response(200, json=self.view(run))
            if method == "DELETE":
                del self.runs[run["id"]]
                return httpx2.Response(204)
        if parts[1:] == ["proposals"] and method == "POST":
            if run["status"] != "running":
                return httpx2.Response(409, json={"detail": "This run takes no more proposals: resume it first"})
            items = body["items"]
            if not 1 <= len(items) <= 2000:
                return httpx2.Response(422, json={"detail": "A batch has between 1 and 2000 proposals"})
            self.batches.append(len(items))
            done = {"created": 0, "replaced": 0, "skipped": 0, "rejected": []}
            labels = {label["id"] for label in self.tasks[run["task_id"]]["labels"]}
            mine = self.proposals[run["id"]]
            for place, item in enumerate(items):
                key = (item["split"], item["row_index"])
                if item["payload"].get("label_id") not in labels:
                    done["rejected"].append({"index": place, "message": "This label is not in the task"})
                elif (run["id"], item["row_index"]) in self.decided:
                    done["skipped"] += 1
                else:
                    done["replaced" if key in mine else "created"] += 1
                    mine[key] = item
            return httpx2.Response(200, json=done)
        return None
