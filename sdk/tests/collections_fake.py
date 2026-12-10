# ruff: noqa: E501
"""The collections in memory, with the rules the SDK relies on: a private one is its owner's (404 for the others), only
its owner changes it (403), an item is in once (409), the list is filtered and paged."""

import re
import uuid
from typing import Any

import httpx2

ME = "ada"
T = "2026-12-01T09:00:00Z"
ROUTE = re.compile(r"^/api/collections/([^/]+)/([^/]+)(/like|/items(?:/(dataset|model)/([^/]+/[^/]+))?)?$")


class FakeCollections:
    def __init__(self) -> None:
        self.collections: list[dict[str, Any]] = []
        self.likes: dict[str, set[str]] = {}

    def add(
        self, owner: str, slug: str, title: str = "", *, visibility: str = "public", items: list | None = None
    ) -> dict:
        found = {
            "id": str(uuid.uuid4()), "owner": owner, "slug": slug, "title": title or slug, "description": "",
            "visibility": visibility, "items": [
                {"type": t, "ref": r, "note": "", "position": i, "added_at": T} for i, (t, r) in enumerate(items or [])
            ],
        }  # fmt: skip
        self.collections.append(found)
        return found

    def view(self, c: dict, *, detail: bool) -> dict:
        shown = {k: v for k, v in c.items() if k != "items"}
        out = {
            **shown, "created_by_username": c["owner"], "created_at": T, "updated_at": T, "can_edit": c["owner"] == ME,
            "items_count": len(c["items"]), "likes": len(self.likes.get(c["id"], ())), "liked_by_me": ME in self.likes.get(c["id"], ()),
        }  # fmt: skip
        return {**out, "items": c["items"]} if detail else out

    def find(self, owner: str, slug: str) -> dict | None:
        return next(
            (c for c in self.collections if (c["owner"], c["slug"]) == (owner, slug) and (c["visibility"] == "public" or owner == ME)),
            None,
        )  # fmt: skip

    def handle(self, request: httpx2.Request, body: Any) -> httpx2.Response | None:
        path, method = request.url.path, request.method
        if path == "/api/collections":
            if method == "POST":
                slug = re.sub(r"[^a-z0-9]+", "-", body["title"].lower()).strip("-")
                made = self.add(ME, slug, body["title"], visibility=body.get("visibility", "public"))
                made["description"] = body.get("description", "")
                return httpx2.Response(201, json=self.view(made, detail=False))
            params = request.url.params
            holds = params.get("holds")
            found = [
                c for c in self.collections
                if (c["visibility"] == "public" or c["owner"] == ME)
                and (not params.get("owner") or c["owner"] == params["owner"])
                and (not params.get("q") or params["q"] in c["title"])
                and (not holds or any(f"{i['type']}:{i['ref']}" == holds for i in c["items"]))
            ]  # fmt: skip
            if params.get("sort") == "likes":
                found.sort(key=lambda c: -len(self.likes.get(c["id"], ())))
            limit, offset = int(params["limit"]), int(params["offset"])
            page = [self.view(c, detail=False) for c in found[offset : offset + limit]]
            return httpx2.Response(200, json={"items": page, "total": len(found), "limit": limit, "offset": offset})
        match = ROUTE.match(path)
        if not match:
            return None
        owner, slug, sub, kind, ref = match.groups()
        c = self.find(owner, slug)
        if c is None:
            return httpx2.Response(404, json={"detail": "This collection does not exist"})
        if sub is None and method == "GET":
            return httpx2.Response(200, json=self.view(c, detail=True))
        if sub == "/like":
            likes = self.likes.setdefault(c["id"], set())
            likes.add(ME) if method == "PUT" else likes.discard(ME)
            return httpx2.Response(200, json={"liked": ME in likes, "likes": len(likes)})
        if owner != ME:
            return httpx2.Response(403, json={"detail": "Only its owner changes a collection"})
        if sub is None and method == "PATCH":
            c.update(body)
            return httpx2.Response(200, json=self.view(c, detail=False))
        if sub is None and method == "DELETE":
            self.collections.remove(c)
            return httpx2.Response(204)
        items = c["items"]
        renumber = lambda: [i.update(position=n) for n, i in enumerate(items)]  # noqa: E731
        if sub == "/items" and method == "POST":
            if any((i["type"], i["ref"]) == (body["type"], body["ref"]) for i in items):
                return httpx2.Response(409, json={"detail": "It is already in the collection"})
            items.append({**body, "position": len(items), "added_at": T})
            return httpx2.Response(201, json=items[-1])
        if sub == "/items" and method == "PUT":
            order = {(i["type"], i["ref"]): n for n, i in enumerate(body["items"])}
            if set(order) != {(i["type"], i["ref"]) for i in items}:
                return httpx2.Response(422, json={"detail": "Every item once, nothing else"})
            items.sort(key=lambda i: order[(i["type"], i["ref"])])
            renumber()
            return httpx2.Response(200, json=[])
        item = next((i for i in items if (i["type"], i["ref"]) == (kind, ref)), None)
        if item is None:
            return httpx2.Response(404, json={"detail": "It is not in the collection"})
        if method == "DELETE":
            items.remove(item)
            renumber()
            return httpx2.Response(204)
        if "note" in body:
            item["note"] = body["note"]
        if body.get("position") is not None:
            items.remove(item)
            items.insert(body["position"], item)
            renumber()
        return httpx2.Response(200, json=item)
