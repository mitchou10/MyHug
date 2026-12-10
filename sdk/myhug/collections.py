"""A collection: a selection of datasets and models, in an order, with a note on why each is there.

A collection holds references (`owner/name`), never copies: what a reader may see of each item is what the platform
lets them see. A private collection is its owner's alone, and only its owner changes a collection."""

from collections.abc import Iterator
from typing import Any, Literal, Self

from myhug._models import CollectionDetailOut, CollectionItemOut, CollectionOut
from myhug.client import Client
from myhug.datasets import split_address

ItemType = Literal["dataset", "model"]
ITEM_TYPES = ("dataset", "model")


def item_body(type: str, ref: str) -> dict[str, str]:
    """What names an item: its type and its address (`owner/name`). A wrong one fails here, before any call."""
    if type not in ITEM_TYPES:
        raise ValueError(f"The type of an item is 'dataset' or 'model', not {type!r}")
    split_address(ref)
    return {"type": type, "ref": ref}


def item_path(type: str, ref: str) -> str:
    item = item_body(type, ref)
    return f"/items/{item['type']}/{item['ref']}"


class Collections:
    """`client.collections`: the collections I can see (the public ones and mine), one by its address, and a new one."""

    def __init__(self, client: Client) -> None:
        self._client = client

    def list(
        self,
        *,
        q: str | None = None,
        owner: str | None = None,
        holds: tuple[ItemType, str] | None = None,
        sort: Literal["updated", "likes"] | None = None,
    ) -> Iterator[CollectionOut]:
        """`holds=("dataset", "ada/reviews")` keeps the collections that hold this dataset or model."""
        params: dict[str, Any] = {"q": q, "owner": owner, "sort": sort}
        if holds is not None:
            item = item_body(*holds)
            params["holds"] = f"{item['type']}:{item['ref']}"
        for item in self._client.paginate("/api/collections", params):
            yield CollectionOut.model_validate(item)

    def get(self, address: str) -> "Collection":
        """The collection at `address` (`owner/slug`), with its items. A private one of someone else is `NotFound`."""
        owner, slug = split_address(address)
        found = self._client.json("GET", f"/api/collections/{owner}/{slug}")
        return Collection(self._client, CollectionDetailOut.model_validate(found))

    def create(
        self, title: str, *, description: str = "", visibility: Literal["public", "private"] = "public"
    ) -> "Collection":
        """A collection in my name. Its address is `my-name/slug`, the slug is made from the title."""
        body = {"title": title, "description": description, "visibility": visibility}
        found = self._client.json("POST", "/api/collections", json=body)
        return self.get(f"{found['owner']}/{found['slug']}")


class Collection:
    def __init__(self, client: Client, info: CollectionDetailOut) -> None:
        self._client = client
        self.info = info

    def __repr__(self) -> str:
        return f"Collection({self.address!r})"

    @property
    def address(self) -> str:
        return f"{self.info.owner}/{self.info.slug}"

    @property
    def _base(self) -> str:
        return f"/api/collections/{self.info.owner}/{self.info.slug}"

    @property
    def items(self) -> list[CollectionItemOut]:
        """What it holds, in order."""
        return list(self.info.items or [])

    def refresh(self) -> Self:
        self.info = CollectionDetailOut.model_validate(self._client.json("GET", self._base))
        return self

    def update(self, **changes: Any) -> Self:
        """Changes `title`, `description` or `visibility`: what is not given stays. The address never changes."""
        self._client.json("PATCH", self._base, json=changes)
        return self.refresh()

    def delete(self) -> None:
        self._client.json("DELETE", self._base)

    def like(self) -> int:
        """Likes it (again: nothing changes). Gives how many people like it."""
        return self._client.json("PUT", f"{self._base}/like")["likes"]

    def unlike(self) -> int:
        return self._client.json("DELETE", f"{self._base}/like")["likes"]

    # ---- the items (its owner only)

    def add(self, type: ItemType, ref: str, *, note: str = "") -> CollectionItemOut:
        """Puts a dataset or a model (`owner/name`) at the end, with why it is there. One the owner cannot see is
        refused, and an item is in a collection once."""
        added = CollectionItemOut.model_validate(
            self._client.json("POST", f"{self._base}/items", json={**item_body(type, ref), "note": note})
        )
        self.refresh()
        return added

    def remove(self, type: ItemType, ref: str) -> None:
        self._client.json("DELETE", f"{self._base}{item_path(type, ref)}")
        self.refresh()

    def set_note(self, type: ItemType, ref: str, note: str) -> CollectionItemOut:
        """Writes why an item is there (an empty note takes it away)."""
        changed = self._client.json("PATCH", f"{self._base}{item_path(type, ref)}", json={"note": note})
        self.refresh()
        return CollectionItemOut.model_validate(changed)

    def move(self, type: ItemType, ref: str, position: int) -> CollectionItemOut:
        """Moves an item to a place (0 is the first)."""
        changed = self._client.json("PATCH", f"{self._base}{item_path(type, ref)}", json={"position": position})
        self.refresh()
        return CollectionItemOut.model_validate(changed)

    def reorder(self, items: list[tuple[ItemType, str]]) -> Self:
        """The whole order: every item of the collection once, nothing else."""
        body = {"items": [item_body(*item) for item in items]}
        self._client.json("PUT", f"{self._base}/items", json=body)
        return self.refresh()
