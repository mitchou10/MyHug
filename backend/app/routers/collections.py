from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.config import settings
from app.routers.deps import ActorDep, CollectionServiceDep
from app.schemas import Page
from app.schemas.collection import CollectionChange, CollectionIn, CollectionOut

router = APIRouter(prefix="/api/collections", tags=["collections"])


@router.get("", summary="The collections I can see: the public ones and mine, the latest changed first")
async def list_collections(
    actor: ActorDep,
    service: CollectionServiceDep,
    q: Annotated[
        str | None, Query(max_length=200, description="Looked for in the address, the title and the description")
    ] = None,
    owner: Annotated[str | None, Query(max_length=100, description="Only those of this person")] = None,
    limit: Annotated[int, Query(ge=1, le=settings.PAGE_SIZE_MAX)] = 12,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[CollectionOut]:
    found, total = await service.list_page(actor, query=q, owner=owner, limit=limit, offset=offset)
    return Page(items=[CollectionOut.of(v) for v in found], total=total, limit=limit, offset=offset)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Make a collection, in my own name")
async def create_collection(data: CollectionIn, actor: ActorDep, service: CollectionServiceDep) -> CollectionOut:
    return CollectionOut.of(await service.create(actor, **data.model_dump()))


@router.get(
    "/{owner}/{slug}",
    summary="One collection",
    description="A private collection of somebody else answers 404, as if it did not exist.",
)
async def get_collection(owner: str, slug: str, actor: ActorDep, service: CollectionServiceDep) -> CollectionOut:
    return CollectionOut.of(await service.get(actor, owner, slug))


@router.patch("/{owner}/{slug}", summary="Change a collection: its owner only (403 for somebody who can only read it)")
async def change_collection(
    owner: str, slug: str, data: CollectionChange, actor: ActorDep, service: CollectionServiceDep
) -> CollectionOut:
    return CollectionOut.of(await service.update(actor, owner, slug, data.model_dump(exclude_unset=True)))


@router.delete("/{owner}/{slug}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a collection: its owner only")
async def delete_collection(owner: str, slug: str, actor: ActorDep, service: CollectionServiceDep) -> Response:
    await service.delete(actor, owner, slug)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
