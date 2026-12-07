from fastapi import APIRouter

from app.routers.deps import ActorDep, DatasetSchemaServiceDep
from app.schemas.dataset_schema import SchemaIn, SchemaOut

router = APIRouter(tags=["datasets"])


@router.get("/api/datasets/{owner}/{name}/schema", summary="The columns of a dataset and what each should hold")
async def get_schema(owner: str, name: str, actor: ActorDep, service: DatasetSchemaServiceDep) -> SchemaOut:
    return SchemaOut.of(await service.get(actor, owner, name))


@router.put(
    "/api/datasets/{owner}/{name}/schema",
    summary="Say what the columns of the latest version hold",
    description="Only the people who can edit the dataset. Only the columns that are named change.",
)
async def put_schema(
    owner: str, name: str, data: SchemaIn, actor: ActorDep, service: DatasetSchemaServiceDep
) -> SchemaOut:
    edits = [c.to_edit() for c in data.columns]
    return SchemaOut.of(await service.put(actor, owner, name, edits, data.null_tokens))
