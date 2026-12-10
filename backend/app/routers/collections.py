from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status

from app.config import settings
from app.routers.deps import ActorDep, CollectionServiceDep
from app.schemas import LikeOut, Page
from app.schemas.collection import (
    CollectionChange,
    CollectionDetailOut,
    CollectionIn,
    CollectionItemChange,
    CollectionItemIn,
    CollectionItemOut,
    CollectionOrderIn,
    CollectionOut,
    ItemType,
)

router = APIRouter(prefix="/api/collections", tags=["collections"])


@router.get("", summary="The collections I can see: the public ones and mine")
async def list_collections(
    actor: ActorDep,
    service: CollectionServiceDep,
    q: Annotated[
        str | None, Query(max_length=200, description="Looked for in the address, the title and the description")
    ] = None,
    owner: Annotated[str | None, Query(max_length=100, description="Only those of this person")] = None,
    holds: Annotated[
        str | None,
        Query(
            pattern=r"^(dataset|model):[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$",
            description="Only those that hold this dataset or model, as `dataset:owner/name` or `model:owner/name`",
        ),
    ] = None,
    sort: Annotated[
        Literal["updated", "likes"], Query(description="The latest changed, or the most liked")
    ] = "updated",
    limit: Annotated[int, Query(ge=1, le=settings.PAGE_SIZE_MAX)] = 12,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[CollectionOut]:
    found, total = await service.list_page(
        actor, query=q, owner=owner, holds=holds, sort=sort, limit=limit, offset=offset
    )
    return Page(items=[CollectionOut.of(v) for v in found], total=total, limit=limit, offset=offset)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Make a collection, in my own name")
async def create_collection(data: CollectionIn, actor: ActorDep, service: CollectionServiceDep) -> CollectionDetailOut:
    return CollectionDetailOut.of(await service.create(actor, **data.model_dump()))


@router.get(
    "/{owner}/{slug}",
    summary="One collection, with what it holds in order",
    description="The items are references (`owner/name`) and notes: the page asks for each dataset or model itself, so "
    "it shows what the reader may see. A private collection of somebody else answers 404, as if it did not exist.",
)
async def get_collection(owner: str, slug: str, actor: ActorDep, service: CollectionServiceDep) -> CollectionDetailOut:
    return CollectionDetailOut.of(await service.get(actor, owner, slug))


@router.patch("/{owner}/{slug}", summary="Change a collection: its owner only (403 for somebody who can only read it)")
async def change_collection(
    owner: str, slug: str, data: CollectionChange, actor: ActorDep, service: CollectionServiceDep
) -> CollectionDetailOut:
    return CollectionDetailOut.of(await service.update(actor, owner, slug, data.model_dump(exclude_unset=True)))


@router.delete("/{owner}/{slug}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a collection: its owner only")
async def delete_collection(owner: str, slug: str, actor: ActorDep, service: CollectionServiceDep) -> Response:
    await service.delete(actor, owner, slug)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- likes


@router.put(
    "/{owner}/{slug}/like",
    summary="Like a collection (liking it again changes nothing)",
    description="Somebody who cannot see a collection cannot like it: a private one is only its owner's.",
)
async def like_collection(owner: str, slug: str, actor: ActorDep, service: CollectionServiceDep) -> LikeOut:
    liked, likes = await service.like(actor, owner, slug)
    return LikeOut(liked=liked, likes=likes)


@router.delete("/{owner}/{slug}/like", summary="Take my like back")
async def unlike_collection(owner: str, slug: str, actor: ActorDep, service: CollectionServiceDep) -> LikeOut:
    liked, likes = await service.unlike(actor, owner, slug)
    return LikeOut(liked=liked, likes=likes)


# ---- what it holds


@router.post(
    "/{owner}/{slug}/items",
    status_code=status.HTTP_201_CREATED,
    summary="Put a dataset or a model at the end of a collection",
    description="Its owner only. Something the person cannot see is refused (422), as one that is already there (409). "
    "Later, when it becomes private or is deleted, it stays in the list: the page shows it as missing.",
)
async def add_item(
    owner: str, slug: str, data: CollectionItemIn, actor: ActorDep, service: CollectionServiceDep
) -> CollectionItemOut:
    return CollectionItemOut.model_validate(await service.add_item(actor, owner, slug, **data.model_dump()))


@router.put(
    "/{owner}/{slug}/items",
    summary="Replace the whole order in one call",
    description="The body names every item of the collection once, and nothing else (422 otherwise).",
)
async def order_items(
    owner: str, slug: str, data: CollectionOrderIn, actor: ActorDep, service: CollectionServiceDep
) -> list[CollectionItemOut]:
    kept = await service.reorder(actor, owner, slug, [(i.type, i.ref) for i in data.items])
    return [CollectionItemOut.model_validate(i) for i in kept]


@router.patch(
    "/{owner}/{slug}/items/{type}/{item_owner}/{item_name}",
    summary="Write the note of an item, and/or move it to a place (0 is the first)",
)
async def change_item(
    owner: str,
    slug: str,
    type: ItemType,
    item_owner: str,
    item_name: str,
    data: CollectionItemChange,
    actor: ActorDep,
    service: CollectionServiceDep,
) -> CollectionItemOut:
    item = await service.update_item(
        actor, owner, slug, type, f"{item_owner}/{item_name}".lower(), **data.model_dump(exclude_unset=True)
    )
    return CollectionItemOut.model_validate(item)


@router.delete(
    "/{owner}/{slug}/items/{type}/{item_owner}/{item_name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Take an item out of a collection",
)
async def remove_item(
    owner: str,
    slug: str,
    type: ItemType,
    item_owner: str,
    item_name: str,
    actor: ActorDep,
    service: CollectionServiceDep,
) -> Response:
    await service.remove_item(actor, owner, slug, type, f"{item_owner}/{item_name}".lower())
    return Response(status_code=status.HTTP_204_NO_CONTENT)
