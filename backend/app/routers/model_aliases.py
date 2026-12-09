from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from app.routers.deps import ActorDep, ModelAliasServiceDep
from app.schemas.model_alias import AliasMoveOut, AliasOut, AliasSet

router = APIRouter(prefix="/api/models/{owner}/{name}/aliases", tags=["model aliases"])

Alias = Annotated[str, Path(min_length=1, max_length=50)]


@router.get("", summary="The aliases of a model, `latest` first")
async def list_aliases(owner: str, name: str, actor: ActorDep, service: ModelAliasServiceDep) -> list[AliasOut]:
    return [AliasOut.of(view) for view in await service.aliases(actor, owner, name)]


@router.get("/moves", summary="Who moved which alias, when, from which version to which: the newest first")
async def list_moves(
    owner: str,
    name: str,
    actor: ActorDep,
    service: ModelAliasServiceDep,
    alias: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AliasMoveOut]:
    return [AliasMoveOut.of(m) for m in await service.moves(actor, owner, name, alias=alias, limit=limit)]


@router.put(
    "/{alias}",
    summary="Point an alias to a version, or move it there",
    description="Only the people who can edit the model. A version that is not ready cannot be pointed to; `latest` "
    "is kept by the platform. The move is written in the history.",
)
async def set_alias(
    owner: str, name: str, alias: Alias, data: AliasSet, actor: ActorDep, service: ModelAliasServiceDep
) -> AliasOut:
    return AliasOut.of(await service.set(actor, owner, name, alias, data.version))


@router.delete("/{alias}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove an alias")
async def delete_alias(owner: str, name: str, alias: Alias, actor: ActorDep, service: ModelAliasServiceDep) -> Response:
    await service.delete(actor, owner, name, alias)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
