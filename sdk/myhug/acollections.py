"""The same as `collections.py`, for asyncio."""

from collections.abc import AsyncIterator
from typing import Any, Literal, Self

from myhug._models import CollectionDetailOut, CollectionItemOut, CollectionOut
from myhug.aclient import AsyncClient
from myhug.collections import ItemType, item_body, item_path
from myhug.datasets import split_address


class AsyncCollections:
    """`client.collections`: the collections I can see (the public ones and mine), one by its address, and a new one."""

    def __init__(self, client: AsyncClient) -> None:
        self._client = client

    async def list(
        self,
        *,
        q: str | None = None,
        owner: str | None = None,
        holds: tuple[ItemType, str] | None = None,
        sort: Literal["updated", "likes"] | None = None,
    ) -> AsyncIterator[CollectionOut]:
        """`holds=("dataset", "ada/reviews")` keeps the collections that hold this dataset or model."""
        params: dict[str, Any] = {"q": q, "owner": owner, "sort": sort}
        if holds is not None:
            item = item_body(*holds)
            params["holds"] = f"{item['type']}:{item['ref']}"
        async for item in self._client.paginate("/api/collections", params):
            yield CollectionOut.model_validate(item)

    async def get(self, address: str) -> "AsyncCollection":
        """The collection at `address` (`owner/slug`), with its items. A private one of someone else is `NotFound`."""
        owner, slug = split_address(address)
        found = await self._client.json("GET", f"/api/collections/{owner}/{slug}")
        return AsyncCollection(self._client, CollectionDetailOut.model_validate(found))

    async def create(
        self, title: str, *, description: str = "", visibility: Literal["public", "private"] = "public"
    ) -> "AsyncCollection":
        """A collection in my name. Its address is `my-name/slug`, the slug is made from the title."""
        body = {"title": title, "description": description, "visibility": visibility}
        found = await self._client.json("POST", "/api/collections", json=body)
        return await self.get(f"{found['owner']}/{found['slug']}")


class AsyncCollection:
    def __init__(self, client: AsyncClient, info: CollectionDetailOut) -> None:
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

    async def refresh(self) -> Self:
        self.info = CollectionDetailOut.model_validate(await self._client.json("GET", self._base))
        return self

    async def update(self, **changes: Any) -> Self:
        """Changes `title`, `description` or `visibility`: what is not given stays. The address never changes."""
        await self._client.json("PATCH", self._base, json=changes)
        return await self.refresh()

    async def delete(self) -> None:
        await self._client.json("DELETE", self._base)

    async def like(self) -> int:
        """Likes it (again: nothing changes). Gives how many people like it."""
        return (await self._client.json("PUT", f"{self._base}/like"))["likes"]

    async def unlike(self) -> int:
        return (await self._client.json("DELETE", f"{self._base}/like"))["likes"]

    # ---- the items (its owner only)

    async def add(self, type: ItemType, ref: str, *, note: str = "") -> CollectionItemOut:
        """Puts a dataset or a model (`owner/name`) at the end, with why it is there. One the owner cannot see is
        refused, and an item is in a collection once."""
        added = CollectionItemOut.model_validate(
            await self._client.json("POST", f"{self._base}/items", json={**item_body(type, ref), "note": note})
        )
        await self.refresh()
        return added

    async def remove(self, type: ItemType, ref: str) -> None:
        await self._client.json("DELETE", f"{self._base}{item_path(type, ref)}")
        await self.refresh()

    async def set_note(self, type: ItemType, ref: str, note: str) -> CollectionItemOut:
        """Writes why an item is there (an empty note takes it away)."""
        changed = await self._client.json("PATCH", f"{self._base}{item_path(type, ref)}", json={"note": note})
        await self.refresh()
        return CollectionItemOut.model_validate(changed)

    async def move(self, type: ItemType, ref: str, position: int) -> CollectionItemOut:
        """Moves an item to a place (0 is the first)."""
        changed = await self._client.json("PATCH", f"{self._base}{item_path(type, ref)}", json={"position": position})
        await self.refresh()
        return CollectionItemOut.model_validate(changed)

    async def reorder(self, items: list[tuple[ItemType, str]]) -> Self:
        """The whole order: every item of the collection once, nothing else."""
        body = {"items": [item_body(*item) for item in items]}
        await self._client.json("PUT", f"{self._base}/items", json=body)
        return await self.refresh()
