"""The runtimes of a model and their calls, in memory: the rules the SDK relies on (a runtime registers, a call is taken
under a lease, answered or failed once, and refused when it is no longer the runtime's)."""

import re
import uuid
from typing import Any

import httpx2

RUNTIME = re.compile(
    r"^/api/models/([^/]+)/([^/]+)/runtimes/([^/]+)(?:/(heartbeat|calls/claim)|/calls/([^/]+)/(result|fail))?$"
)


class FakeRuntimes:
    def __init__(self) -> None:
        self.registry: dict[str, dict[str, Any]] = {}
        self.heartbeats = 0
        self.queue: list[dict[str, Any]] = []
        self.calls: dict[str, dict[str, Any]] = {}  # call id -> what the server keeps of it
        self.lost: set[str] = set()  # calls whose lease ended: answering them is refused with 404
        self.refuse_answer = ""  # the reason to give to refuse an answer (422)
        self.claims = 0

    def give(self, version: int, input: Any, **params: Any) -> str:
        """A call for the next claim. Returns its id."""
        call = str(uuid.uuid4())
        self.queue.append({"id": call, "version": version, "input": input, "params": params})
        self.calls[call] = {"answer": None, "failure": None}
        return call

    def handle(self, request: httpx2.Request, body: Any) -> httpx2.Response | None:
        found = RUNTIME.match(request.url.path)
        if found is None:
            return None
        owner, name, runtime, what, call_id, action = found.groups()
        key, method = f"{owner}/{name}/{runtime}", request.method
        if what is None and call_id is None and method == "PUT":
            self.registry[key] = {"body": body, "left": False}
            return httpx2.Response(200, json={"owner": owner, "name": name, **body})
        known = self.registry.get(key)
        if known is None:
            return httpx2.Response(404, json={"detail": "This runtime does not exist"})
        if what is None and call_id is None and method == "DELETE":
            known["left"] = True
            return httpx2.Response(204)
        if known["left"]:
            return httpx2.Response(409, json={"detail": "This runtime left: register it again"})
        if what == "heartbeat":
            self.heartbeats += 1
            return httpx2.Response(200, json={"owner": owner, "name": name})
        if what == "calls/claim":
            self.claims += 1
            taken, self.queue = self.queue[: known["body"]["max_calls"]], self.queue[known["body"]["max_calls"] :]
            return httpx2.Response(
                200, json={"calls": [{**c, "lease_expires_at": "2026-12-09T10:00:00Z"} for c in taken]}
            )
        call = self.calls.get(call_id or "")
        if call is None or call_id in self.lost or call["answer"] is not None or call["failure"] is not None:
            return httpx2.Response(404, json={"detail": "This call is not one this runtime holds"})
        if action == "fail":
            call["failure"] = body["error"]
            return httpx2.Response(204)
        if self.refuse_answer:
            call["failure"] = self.refuse_answer
            return httpx2.Response(422, json={"detail": self.refuse_answer})
        call["answer"] = body["output"]
        return httpx2.Response(204)
