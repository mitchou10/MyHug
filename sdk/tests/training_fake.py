"""The trainers and their jobs, in memory: the rules the SDK relies on (a job is taken under a lease, progress says
whether a person stopped it, the files go in parts to the storage, the result is refused when the lease is gone)."""

import json
import re
import uuid
from typing import Any

import httpx2

TRAINER = re.compile(
    r"^/api/trainers/([^/]+)/([^/]+)(?:/(heartbeat|claim)|/jobs/([^/]+)/(progress|fail|result/files|result/parts|result))?$"
)
STORAGE = "https://storage.test"


class FakeTraining:
    def __init__(self, platform: Any) -> None:
        self.platform = platform
        self.registry: dict[str, dict[str, Any]] = {}
        self.heartbeats = 0
        self.queue: list[dict[str, Any]] = []
        self.jobs: dict[str, dict[str, Any]] = {}  # job id -> what the server keeps of it
        self.stop: set[str] = set()  # jobs a person stopped
        self.lost: set[str] = set()  # jobs whose lease ended: every call is refused with 409
        self.refuse_result = ""  # the reason to give to refuse the result (422)

    def give(
        self, task: dict[str, Any], train: list[dict[str, Any]], held_out: list[dict[str, Any]], **params: Any
    ) -> str:
        """A job for the next claim, with its two files in the storage. Returns its id."""
        job = str(uuid.uuid4())
        for part, rows in (("train", train), ("held_out", held_out)):
            self.platform.files[f"{job}-{part}"] = b"".join(json.dumps(r).encode() + b"\n" for r in rows)
        self.queue.append({"job": job, "task": task, "params": params, "train": len(train), "held_out": len(held_out)})
        self.jobs[job] = {"lease": str(uuid.uuid4()), "progress": [], "files": {}, "failure": None, "result": None}
        return job

    def claim(self) -> dict[str, Any]:
        if not self.queue:
            return {
                "lease": None,
                "expires_at": None,
                "job": None,
                "task": None,
                "labels": [],
                "params": {},
                "data": {},
            }
        queued = self.queue.pop(0)
        task, job = queued["task"], queued["job"]
        return {
            "lease": self.jobs[job]["lease"],
            "expires_at": "2026-12-09T10:00:00Z",
            "job": job,
            "task": {"id": task["id"], "type": task["type"], "name": task["name"], "config": task["config"]},
            "labels": task["labels"],
            "params": queued["params"],
            "data": {
                part: {"url": f"{STORAGE}/get/{job}-{part}", "rows": queued[part], "format": "jsonl"}
                for part in ("train", "held_out")
            },
        }

    def handle(self, request: httpx2.Request, body: Any) -> httpx2.Response | None:
        found = TRAINER.match(request.url.path)
        if found is None:
            return None
        owner, name, what, job_id, action = found.groups()
        address, method = f"{owner}/{name}", request.method
        known = self.registry.get(address)
        if what is None and job_id is None and method == "PUT":
            self.registry[address] = {"body": body, "left": False}
            return httpx2.Response(200, json={"owner": owner, "name": name, **body})
        if known is None:
            return httpx2.Response(404, json={"detail": "This trainer does not exist"})
        if what is None and job_id is None and method == "DELETE":
            known["left"] = True
            return httpx2.Response(204)
        if known["left"]:
            return httpx2.Response(409, json={"detail": "This trainer left: register it again"})
        if what == "heartbeat":
            self.heartbeats += 1
            return httpx2.Response(200, json={"owner": owner, "name": name, "stop": sorted(self.stop)})
        if what == "claim":
            return httpx2.Response(200, json=self.claim())
        job = self.jobs.get(job_id or "")
        if job is None:
            return httpx2.Response(404, json={"detail": "This training does not exist"})
        if job_id in self.lost or body.get("lease") != job["lease"]:
            return httpx2.Response(409, json={"detail": "The lease of this training ended"})
        return self.job_call(job, job_id or "", action or "", body)

    def job_call(self, job: dict[str, Any], job_id: str, action: str, body: Any) -> httpx2.Response:
        if action == "progress":
            job["progress"].append({k: v for k, v in body.items() if k != "lease"})
            return httpx2.Response(200, json={"stop": job_id in self.stop})
        if action == "fail":
            job["failure"] = body["reason"]
            return httpx2.Response(204)
        if action == "result/files":
            upload = str(uuid.uuid4())
            job["upload"] = upload
            job["announced"] = body
            files = []
            for f in body["files"]:
                entry = {
                    "id": str(uuid.uuid4()),
                    "path": f["path"],
                    "size_bytes": f["size"],
                    "part_size": 8,
                    "already_stored": False,
                }
                entry["parts_count"] = -(-f["size"] // 8)
                files.append(entry)
            job["entries"] = files
            return httpx2.Response(
                201, json={"id": upload, "status": "open", "expires_at": "2026-12-09T10:00:00Z", "files": files}
            )
        if action == "result/parts":
            url = f"{STORAGE}/put/{job['upload']}/{body['file_id']}/{body['numbers'][0]}"
            return httpx2.Response(200, json={"parts": [{"number": body["numbers"][0], "url": url}], "expires_in": 60})
        if self.refuse_result:
            return httpx2.Response(422, json={"detail": self.refuse_result})
        for entry in job["entries"]:
            parts = [self.platform.parts[(job["upload"], entry["id"], n)] for n in range(1, entry["parts_count"] + 1)]
            job["files"][entry["path"]] = b"".join(parts)
        job["result"] = body
        return httpx2.Response(
            200, json={"model": "ada/reviews-sentiment", "version": 1, "evaluation": str(uuid.uuid4())}
        )
