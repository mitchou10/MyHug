"""The datasets and the models of the fake platform: what `GET /api/datasets/ada/sentiment` and the like answer, with
versions that inherit the files of the one before (an upload adds, replaces, removes)."""

import hashlib
import re
import uuid
from typing import Any

import httpx2

NOW = "2026-11-01T09:00:00Z"


def declared(inference: dict | None) -> dict | None:
    """How the platform shows what a person said of how the predictions were made."""
    if not inference:
        return None
    given = inference.get("hardware")
    hardware = None
    if given:
        hardware = {key: given.get(key) for key in ("device", "cpu", "cpu_cores", "ram_gb", "os", "runtime")}
        hardware["gpus"] = [{"name": g["name"], "memory_gb": g.get("memory_gb")} for g in given.get("gpus", [])]
    return {"seconds": inference.get("seconds"), "ms_per_item": None, "hardware": hardware, "origin": "declared"}


METRICS = {
    "classification": ["accuracy", "precision", "recall", "f1", "auc"],
    "regression": ["mae", "rmse", "r2", "mape"],
}
PRIMARY = {"classification": "accuracy", "regression": "mae"}
IDENTITY = ("label", "contract", "hyperparameters", "trained_on")
HIGHER_IS_WORSE = {"mae", "rmse", "mape"}
ROUTE = re.compile(r"^/api/(datasets|models)/([^/]+)/([^/]+)(/.*)?$")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def split_of(path: str) -> str | None:
    for word, name in (("train", "train"), ("test", "test"), ("val", "validation")):
        if word in path:
            return name
    return None


class Entity:
    def __init__(self, kind: str, owner: str, name: str) -> None:
        self.kind, self.owner, self.name = kind, owner, name
        self.versions: list[
            dict[str, Any]
        ] = []  # each: {"number", "status", "error", "message", "files": {path: bytes}, "code"}
        self.members: dict[str, str] = {}
        self.likes = 0
        self.liked = False
        self.endpoint: dict[str, Any] | None = None
        self.fields: dict[str, Any] = {}
        self.aliases: dict[str, int] = {}
        self.moves: list[dict[str, Any]] = []

    @property
    def address(self) -> str:
        return f"{self.owner}/{self.name}"

    def latest(self) -> dict[str, Any] | None:
        return self.versions[-1] if self.versions else None

    def file_rows(self, version: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {
                "path": path,
                "size_bytes": len(data),
                "sha256": sha(data) if version.get("fingerprinted", True) else None,
                "content_type": "application/octet-stream",
                "split": split_of(path) if self.kind == "datasets" else None,
                "rows": None,
                "columnar": path in version.get("parquet", {}),
            }
            for path, data in sorted(version["files"].items())
        ]

    def info(self) -> dict[str, Any]:
        latest = self.latest()
        number = latest["number"] if latest else 0
        base: dict[str, Any] = {
            "id": "00000000-0000-0000-0000-000000000001", "owner": self.owner, "name": self.name, "description": "",
            "license": "", "tags": [], "visibility": "public", "downloads": 0, "likes": self.likes, "liked": self.liked,
            "version": number, "size_bytes": sum(len(d) for d in latest["files"].values()) if latest else 0,
            "created_by": "u1", "created_by_username": self.owner, "created_at": NOW, "updated_at": NOW, "card": "",
            "can_edit": True,
        }  # fmt: skip
        if self.kind == "datasets":
            splits = sorted({split_of(p) for p in (latest["files"] if latest else {}) if split_of(p)})
            base |= {
                "modality": "text", "language": "", "rows": None, "processing": None, "columns": [],
                "splits": [{"name": s, "rows": 0, "files": 1} for s in splits],
            }  # fmt: skip
        else:
            base |= {
                "tasks": ["classification"], "inputs": ["text"], "library": "", "languages": [], "code_url": None,
                "parameters": None, "trained_on": [], "serving": None,
            }  # fmt: skip
        return base | self.fields

    def version_view(self, version: dict[str, Any], *, files: bool = False) -> dict[str, Any]:
        view: dict[str, Any] = {
            "number": version["number"], "status": version["status"], "error": version.get("error"),
            "message": version.get("message", ""), "size_bytes": sum(len(d) for d in version["files"].values()),
            "created_by": "u1", "created_by_username": self.owner, "created_at": NOW,
        }  # fmt: skip
        if self.kind == "datasets":
            view |= {"rows": None, "columns": []}
        else:
            code = version.get("code")
            view |= {
                "label": version.get("label"), "contract": version.get("contract"),
                "hyperparameters": version.get("hyperparameters"), "trained_on": [
                    {"dataset": t["dataset"], "private": False, "version": t.get("version"), "split": t.get("split"),
                     "task": t.get("task"), "rows": t.get("rows"), "role": t.get("role", "train")}
                    for t in version.get("trained_on", [])
                ],
                "servable": False,
                "code": {
                    "url": code["url"], "ref": code.get("ref"), "ref_kind": "unknown", "path": code.get("path"),
                    "entrypoint": code.get("entrypoint"), "sha": None, "state": "unresolved", "error": None,
                }
                if code
                else None,
            }  # fmt: skip
        if files:
            view["files"] = self.file_rows(version)
        return view


class Catalog:
    def __init__(self, platform: Any) -> None:
        self.platform = platform
        self.entities: dict[tuple[str, str], Entity] = {}
        self.evaluations: dict[str, dict[str, Any]] = {}  # id -> evaluation, by `ada/model`
        self.started: list[dict[str, Any]] = []
        self.registered: list[dict[str, Any]] = []
        self.predictions: list[Any] = []
        self.created: list[dict[str, Any]] = []
        self.parquet_asked: list[str] = []

    def add(self, kind: str, address: str, files: dict[str, bytes] | None = None, *, status: str = "ready") -> Entity:
        owner, name = address.split("/")
        entity = Entity(kind, owner, name)
        self.entities[(kind, address)] = entity
        if files is not None:
            self.new_version(entity, files, status=status)
        return entity

    def new_version(self, entity: Entity, files: dict[str, bytes], *, status: str = "ready", **extra: Any) -> dict:
        version = {"number": len(entity.versions) + 1, "status": status, "files": dict(files), **extra}
        entity.versions.append(version)
        for data in files.values():
            self.platform.files[f"blob-{sha(data)}"] = data
        return version

    # ---- routes

    def handle(self, request: httpx2.Request, body: Any) -> httpx2.Response | None:
        if request.method == "GET" and request.url.path == "/api/metrics":
            return httpx2.Response(
                200,
                json=[
                    {
                        "task": task,
                        "metrics": [
                            {
                                "id": m,
                                "name": m.upper(),
                                "higher": m not in HIGHER_IS_WORSE,
                                "primary": m == PRIMARY[task],
                            }
                            for m in ids
                        ],
                        "default_shown": ids[:2],
                    }
                    for task, ids in METRICS.items()
                ],
            )
        if request.method == "POST" and request.url.path in ("/api/datasets", "/api/models"):
            kind = request.url.path.removeprefix("/api/")
            entity = self.add(kind, f"ada/{body['name']}")
            entity.fields = {k: v for k, v in body.items() if k != "name"}
            self.created.append(body)
            return httpx2.Response(201, json=entity.info())
        found = ROUTE.match(request.url.path)
        if not found:
            return None
        kind, owner, name, rest = found.group(1), found.group(2), found.group(3), found.group(4) or ""
        method = request.method
        params = dict(request.url.params)
        if rest == "/uploads":
            return None  # the uploads are the platform's
        entity = self.entities.get((kind, f"{owner}/{name}"))
        if entity is None:
            return httpx2.Response(404, json={"detail": "This does not exist"})
        if rest == "" and method == "GET":
            return httpx2.Response(200, json=entity.info())
        if rest == "" and method == "PATCH":
            entity.fields |= body
            return httpx2.Response(200, json=entity.info())
        if rest == "" and method == "DELETE":
            del self.entities[(kind, entity.address)]
            return httpx2.Response(204)
        declare = re.match(r"^/versions/(\d+)/evaluations$", rest)
        if kind == "models" and declare and method == "POST":
            return self.declared_route(entity, int(declare.group(1)), body)
        if kind == "models" and rest.startswith("/evaluations"):
            return self.evaluations_route(entity, rest, method, params, body)
        if rest == "/like":
            entity.liked = method == "PUT"
            entity.likes += 1 if method == "PUT" else -1
            return httpx2.Response(200, json={"liked": entity.liked, "likes": entity.likes})
        if rest == "/versions" and method == "GET":
            return httpx2.Response(200, json=[entity.version_view(v) for v in reversed(entity.versions)])
        if rest == "/versions" and method == "POST":
            version = self.new_version(
                entity,
                entity.latest()["files"] if entity.latest() else {},
                status="ready",
                code=body["code"],
                message=body.get("message", ""),
                **{k: body[k] for k in IDENTITY if k in body},
            )
            return httpx2.Response(201, json=entity.version_view(version))
        alias = re.match(r"^/aliases(?:/([^/]+))?$", rest)
        if alias and kind == "models":
            return self.aliases_route(entity, alias.group(1), method, params, body)
        numbered = re.match(r"^/versions/([^/]+)$", rest)
        if numbered:
            version = self.pick(entity, numbered.group(1))
            if version is None:
                return httpx2.Response(404, json={"detail": "This version does not exist"})
            if method == "DELETE":
                entity.versions.remove(version)
                return httpx2.Response(204)
            return httpx2.Response(200, json=entity.version_view(version, files=True))
        if rest == "/files" and method == "GET":
            version = self.pick(entity, params.get("version"))
            return (
                httpx2.Response(200, json=entity.file_rows(version))
                if version
                else httpx2.Response(404, json={"detail": "No version"})
            )
        if rest.startswith("/files/") and method == "GET":
            version = self.pick(entity, params.get("version"))
            path = rest.removeprefix("/files/")
            if version is None or path not in version["files"]:
                return httpx2.Response(404, json={"detail": "This file does not exist"})
            if params.get("format") == "parquet":
                self.parquet_asked.append(path)
                data = version.get("parquet", {}).get(path)
                if data is None:
                    return httpx2.Response(404, json={"detail": "No copy of this file in Parquet is ready"})
                self.platform.files[f"blob-{sha(data)}"] = data
                return httpx2.Response(302, headers={"location": self.platform.address(f"blob-{sha(data)}")})
            return httpx2.Response(
                302, headers={"location": self.platform.address(f"blob-{sha(version['files'][path])}")}
            )
        if rest == "/members" and method == "GET":
            return httpx2.Response(
                200,
                json=[
                    {"user_id": u, "role": r, "added_by": "u1", "created_at": NOW} for u, r in entity.members.items()
                ],
            )
        member = re.match(r"^/members/([^/]+)$", rest)
        if member and method == "PUT":
            entity.members[member.group(1)] = body["role"]
            return httpx2.Response(
                200, json={"user_id": member.group(1), "role": body["role"], "added_by": "u1", "created_at": NOW}
            )
        if member and method == "DELETE":
            entity.members.pop(member.group(1), None)
            return httpx2.Response(204)
        if rest == "/endpoint":
            if method == "PUT":
                entity.endpoint = {
                    "alias": None,
                    "api": None,
                    "auth_header": None,
                    "has_auth": False,
                    "available": True,
                    "updated_at": NOW,
                    **body,
                }
            if method == "DELETE":
                entity.endpoint = None
                return httpx2.Response(204)
            if entity.endpoint is None:
                return httpx2.Response(404, json={"detail": "No endpoint"})
            return httpx2.Response(200, json=entity.endpoint)
        if rest == "/predict" and method == "POST":
            self.predictions.append(body["input"])
            return httpx2.Response(200, json={"output": {"echo": body["input"]}, "took_ms": 3})
        return None

    PART = 4  # bytes: a few parts even for a tiny file

    def declared_route(self, entity: Entity, number: int, body: Any) -> httpx2.Response:
        """An evaluation made elsewhere: kept as it is said, `declared`, done at once."""
        if not any(v["number"] == number for v in entity.versions):
            return httpx2.Response(404, json={"detail": "This version does not exist"})
        self.registered.append(body)
        identifier = str(uuid.uuid4())
        view = {
            "id": identifier, "version": number, "task": body["task"], "dataset": body.get("dataset"),
            "dataset_version": body.get("dataset_version"), "split": body.get("split"), "input_column": None,
            "target_column": None, "key_column": None, "prediction_column": "prediction", "predictions_format": None,
            "predictions_size": None, "items": body.get("items"), "source": "declared", "status": "done",
            "error": None, "results": body["metrics"], "hidden": 0, "shown": body.get("shown") or list(body["metrics"]),
            "note": body.get("note", ""), "inference": None, "created_by_username": "ada", "created_at": NOW,
            "finished_at": NOW, "can_edit": True,
        }  # fmt: skip
        self.evaluations[identifier] = {"model": entity.address, "view": view, "size": 0, "data": None}
        return httpx2.Response(201, json=view)

    def evaluations_route(self, entity: Entity, rest: str, method: str, params: dict, body: Any) -> httpx2.Response:
        mine = [e for e in self.evaluations.values() if e["model"] == entity.address]
        if rest == "/evaluations" and method == "GET":
            found = [
                e["view"]
                for e in reversed(mine)
                if params.get("task") in (None, e["view"]["task"])
                and params.get("version") in (None, str(e["view"]["version"]))
            ]
            start = int(params.get("offset", 0))
            return httpx2.Response(200, json=found[start : start + int(params.get("limit", 50))])
        if rest == "/evaluations" and method == "POST":
            self.started.append(body)
            if body["task"] not in METRICS:
                return httpx2.Response(422, json={"detail": f"This model does not do {body['task']}"})
            if body["dataset"] == "ada/nothing":
                return httpx2.Response(422, json={"detail": "No dataset ada/nothing"})
            identifier = str(uuid.uuid4())
            view = {
                "id": identifier, "version": body["version"], "task": body["task"], "dataset": body["dataset"],
                "dataset_version": body.get("dataset_version") or 1, "split": body["split"],
                "input_column": body.get("input_column"), "target_column": body["target_column"],
                "key_column": body.get("key_column"), "prediction_column": body.get("prediction_column", "prediction"),
                "predictions_format": body["format"], "predictions_size": body["size"], "items": None,
                "source": "predictions", "status": "uploading", "error": None, "results": {}, "hidden": 0, "shown": [],
                "note": body.get("note", ""), "inference": declared(body.get("inference")),
                "created_by_username": "ada", "created_at": NOW, "finished_at": None,
                "can_edit": True,
            }  # fmt: skip
            self.evaluations[identifier] = {"model": entity.address, "view": view, "size": body["size"], "data": None}
            return httpx2.Response(201, json=view)
        found = re.match(r"^/evaluations/([^/]+)(/.*)?$", rest)
        if not found:
            return httpx2.Response(404, json={"detail": "No such route"})
        item = self.evaluations.get(found.group(1))
        if item is None or item["model"] != entity.address:
            return httpx2.Response(404, json={"detail": "This evaluation does not exist"})
        view, tail = item["view"], found.group(2) or ""
        count = -(-item["size"] // self.PART)
        if tail == "/upload" and method == "GET":
            received = [
                {"number": n, "size": len(data)}
                for (uid, _, n), data in sorted(self.platform.parts.items())
                if uid == f"evaluation-{found.group(1)}"
            ]
            return httpx2.Response(
                200,
                json={
                    "status": view["status"], "size_bytes": item["size"], "part_size": self.PART,
                    "parts_count": count, "expires_at": NOW,
                    "received": received if params.get("parts") == "true" else None,
                },
            )  # fmt: skip
        if tail == "/upload/parts" and method == "POST":
            if view["status"] != "uploading":
                return httpx2.Response(409, json={"detail": "This upload is closed"})
            urls = [
                {
                    "number": n,
                    "url": f"https://storage.test/put/evaluation-{found.group(1)}/file/{n}?sig={self.platform.next_sig()}",
                }
                for n in body["numbers"]
            ]
            return httpx2.Response(200, json={"parts": urls, "expires_in": 600})
        if tail == "/upload/complete" and method == "POST":
            if view["status"] == "uploading":
                got = {n: d for (uid, _, n), d in self.platform.parts.items() if uid == f"evaluation-{found.group(1)}"}
                if sorted(got) != list(range(1, count + 1)):
                    return httpx2.Response(
                        422,
                        json={
                            "detail": f"Part {min(set(range(1, count + 1)) - set(got))} of the predictions is missing"
                        },
                    )
                item["data"] = b"".join(got[n] for n in sorted(got))
                view["status"] = "pending"
            return httpx2.Response(200, json=view)
        if tail == "" and method == "GET":
            return httpx2.Response(200, json=view)
        if tail == "" and method == "DELETE":
            del self.evaluations[found.group(1)]
            return httpx2.Response(204)
        if tail == "/shown" and method == "PUT":
            if bad := [m for m in body["shown"] if m not in view["results"]]:
                return httpx2.Response(422, json={"detail": f"{bad[0]} cannot be shown: the result has no such metric"})
            view["shown"] = body["shown"]
            return httpx2.Response(200, json=view)
        return httpx2.Response(404, json={"detail": "No such route"})

    def finish(
        self, evaluation_id: str, results: dict[str, float], *, shown: list[str] | None = None, error: str | None = None
    ) -> None:
        """What the worker does: computes the metrics of an evaluation whose predictions are there (or fails)."""
        view = self.evaluations[evaluation_id]["view"]
        if error is not None:
            view.update(status="failed", error=error)
            return
        task_metrics = METRICS[view["task"]]
        view.update(
            status="done",
            results=results,
            shown=shown if shown is not None else [m for m in task_metrics if m in results][:2],
            finished_at=NOW,
        )

    @staticmethod
    def pick(entity: Entity, number: str | None) -> dict[str, Any] | None:
        if number is None or number == "latest":
            return entity.latest()
        if str(number).isdigit():
            return next((v for v in entity.versions if v["number"] == int(number)), None)
        target = entity.aliases.get(str(number))
        return next((v for v in entity.versions if v["number"] == target), None)

    def aliases_route(self, entity: Entity, name: str | None, method: str, params: dict, body: Any) -> httpx2.Response:
        if name is None and method == "GET":
            latest = entity.latest()
            shown = [{"name": "latest", "version": latest["number"], "automatic": True}] if latest else []
            shown += [{"name": n, "version": v, "automatic": False} for n, v in sorted(entity.aliases.items())]
            return httpx2.Response(200, json=[{"set_by_username": None, "set_at": None, **a} for a in shown])
        if name == "moves" and method == "GET":
            wanted = params.get("alias")
            found = [m for m in reversed(entity.moves) if wanted in (None, m["alias"])]
            return httpx2.Response(200, json=found[: int(params.get("limit", 50))])
        if name is not None and method == "PUT":
            target = self.pick(entity, str(body["version"]))
            if target is None:
                return httpx2.Response(404, json={"detail": "This version does not exist"})
            entity.moves.append(
                {"alias": name, "action": "set", "from_version": entity.aliases.get(name),
                 "to_version": target["number"], "moved_by_username": "ada", "moved_at": NOW}
            )  # fmt: skip
            entity.aliases[name] = target["number"]
            return httpx2.Response(
                200,
                json={
                    "name": name,
                    "version": target["number"],
                    "automatic": False,
                    "set_by_username": "ada",
                    "set_at": NOW,
                },
            )
        if name is not None and method == "DELETE":
            if name not in entity.aliases:
                return httpx2.Response(404, json={"detail": "This alias does not exist"})
            entity.moves.append(
                {"alias": name, "action": "removed", "from_version": entity.aliases.pop(name), "to_version": None,
                 "moved_by_username": "ada", "moved_at": NOW}
            )  # fmt: skip
            return httpx2.Response(204)
        return httpx2.Response(404, json={"detail": "No such route"})

    def announced(self, kind: str, address: str, body: dict[str, Any]) -> Entity | None:
        return self.entities.get((kind, address))

    def completed(
        self, entity: Entity, announcement: dict[str, Any], assembled: dict[str, bytes], held: dict[str, bytes]
    ) -> dict:
        """The version an upload makes: what was there, minus `remove`, plus the files sent (or already held)."""
        latest = entity.latest()
        files = dict(latest["files"]) if latest else {}
        for path in announcement["remove"]:
            files.pop(path, None)
        for item in announcement["files"]:
            data = assembled.get(item["path"], held.get(item.get("sha256") or ""))
            if data is not None:
                files[item["path"]] = data
        code = announcement.get("code")
        identity = {k: announcement[k] for k in IDENTITY if k in announcement}
        return self.new_version(entity, files, status="pending", message=announcement["message"], code=code, **identity)
