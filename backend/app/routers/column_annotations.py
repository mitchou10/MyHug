import uuid

from fastapi import APIRouter, Response, status

from app.routers.deps import ActorDep, ColumnAnnotationServiceDep
from app.schemas.annotation import ProposalOut
from app.schemas.column_annotation import ApplyIn, ColumnDescriptionIn, ColumnDescriptionOut, ColumnSummaryOut
from app.schemas.dataset_schema import SchemaColumnOut

router = APIRouter(tags=["annotation"])


@router.get("/api/tasks/{task_id}/columns", summary="My descriptions of the columns")
async def my_columns(
    task_id: uuid.UUID, actor: ActorDep, service: ColumnAnnotationServiceDep
) -> list[ColumnDescriptionOut]:
    return [ColumnDescriptionOut.of(c) for c in await service.mine(actor, task_id)]


@router.get(
    "/api/tasks/{task_id}/columns/proposals",
    summary="What models proposed for the columns, that I have not decided on yet",
    description="Nothing counts until you describe the column yourself (`PUT` with the `proposal_id`) or reject it "
    "(`POST /api/proposals/{id}/reject`).",
)
async def proposals(task_id: uuid.UUID, actor: ActorDep, service: ColumnAnnotationServiceDep) -> list[ProposalOut]:
    return [ProposalOut.of(p) for p in await service.suggestions(actor, task_id)]


@router.get(
    "/api/tasks/{task_id}/columns/summary",
    summary="What everybody said of each column, and where they disagree",
    description="Only the people who can edit the dataset.",
)
async def summary(task_id: uuid.UUID, actor: ActorDep, service: ColumnAnnotationServiceDep) -> list[ColumnSummaryOut]:
    return [ColumnSummaryOut.of(c) for c in await service.summary(actor, task_id)]


@router.put(
    "/api/tasks/{task_id}/columns/{column_name}",
    summary="Describe a column (or change my description): the same call twice changes nothing",
)
async def put_column(
    task_id: uuid.UUID,
    column_name: str,
    data: ColumnDescriptionIn,
    actor: ActorDep,
    service: ColumnAnnotationServiceDep,
) -> ColumnDescriptionOut:
    saved = await service.put(
        actor, task_id, column_name, data.to_body(), proposal_id=data.proposal_id, decision_ms=data.decision_ms
    )
    return ColumnDescriptionOut.of(saved)


@router.delete(
    "/api/tasks/{task_id}/columns/{column_name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Take back my description of a column",
)
async def delete_column(
    task_id: uuid.UUID, column_name: str, actor: ActorDep, service: ColumnAnnotationServiceDep
) -> Response:
    await service.take_back(actor, task_id, column_name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/tasks/{task_id}/columns/{column_name}/apply",
    summary="Take a proposal as the schema of the column in the dataset",
    description="Only the people who can edit the dataset. It is the only way for an annotation to change the schema "
    "of reference of a dataset.",
)
async def apply_column(
    task_id: uuid.UUID, column_name: str, data: ApplyIn, actor: ActorDep, service: ColumnAnnotationServiceDep
) -> SchemaColumnOut:
    return SchemaColumnOut.of(await service.apply(actor, task_id, column_name, data.annotator))
