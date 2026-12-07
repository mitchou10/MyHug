import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status

from app.routers.deps import ActorDep, AnnotationExportServiceDep, AnnotationServiceDep
from app.schemas.annotation import (
    AnswerIn,
    AnswerOut,
    LabelIn,
    LabelOut,
    LabelPatch,
    ProgressOut,
    RowsOut,
    TaskIn,
    TaskOut,
    TaskPatch,
)
from app.services.annotations import AnswerBody

router = APIRouter(tags=["annotation"])


@router.get("/api/datasets/{owner}/{name}/tasks", summary="The tasks of annotation of a dataset")
async def list_tasks(owner: str, name: str, actor: ActorDep, service: AnnotationServiceDep) -> list[TaskOut]:
    return [TaskOut.from_view(view) for view in await service.tasks(actor, owner, name)]


@router.post(
    "/api/datasets/{owner}/{name}/tasks",
    status_code=status.HTTP_201_CREATED,
    summary="Make a task of annotation: a text to classify in each row of the dataset",
    description="Only the people who can edit the dataset. The task follows the dataset: it reads the rows of its "
    "latest version.",
)
async def create_task(owner: str, name: str, data: TaskIn, actor: ActorDep, service: AnnotationServiceDep) -> TaskOut:
    view = await service.create(
        actor,
        owner,
        name,
        task_name=data.name,
        type=data.type,
        text_column=data.text_column,
        labels=[label.to_input() for label in data.labels],
        scale=data.scale.to_input() if data.scale else None,
        multiple=data.multiple,
        max_points=data.max_points,
        tracks=data.tracks,
    )
    return TaskOut.from_view(view)


@router.get("/api/tasks/{task_id}", summary="One task, with its labels")
async def get_task(task_id: uuid.UUID, actor: ActorDep, service: AnnotationServiceDep) -> TaskOut:
    return TaskOut.from_view(await service.get(actor, task_id))


@router.patch("/api/tasks/{task_id}", summary="Rename a task, close it or open it again")
async def update_task(task_id: uuid.UUID, data: TaskPatch, actor: ActorDep, service: AnnotationServiceDep) -> TaskOut:
    view = await service.update(
        actor,
        task_id,
        name=data.name,
        status=data.status,
        scale=data.scale.to_input() if data.scale else None,
        tracks=data.tracks,
    )
    return TaskOut.from_view(view)


@router.delete(
    "/api/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a task, its labels and all its answers",
)
async def delete_task(task_id: uuid.UUID, actor: ActorDep, service: AnnotationServiceDep) -> Response:
    await service.delete(actor, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- labels


@router.post("/api/tasks/{task_id}/labels", status_code=status.HTTP_201_CREATED, summary="Add a label")
async def add_label(task_id: uuid.UUID, data: LabelIn, actor: ActorDep, service: AnnotationServiceDep) -> LabelOut:
    return LabelOut.of(await service.add_label(actor, task_id, data.to_input()))


@router.patch(
    "/api/tasks/{task_id}/labels/{label_id}",
    summary="Rename or describe a label: the answers that use it follow, nothing is lost",
)
async def update_label(
    task_id: uuid.UUID, label_id: uuid.UUID, data: LabelPatch, actor: ActorDep, service: AnnotationServiceDep
) -> LabelOut:
    extras = data.model_dump(include={"kind", "value_type", "formats", "examples"}, exclude_none=True)
    label = await service.update_label(
        actor, task_id, label_id, name=data.name, description=data.description, extras=extras
    )
    return LabelOut.of(label)


@router.delete(
    "/api/tasks/{task_id}/labels/{label_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Stop offering a label: the answers that use it keep it",
)
async def delete_label(
    task_id: uuid.UUID, label_id: uuid.UUID, actor: ActorDep, service: AnnotationServiceDep
) -> Response:
    await service.delete_label(actor, task_id, label_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- rows and answers


@router.get("/api/tasks/{task_id}/rows", summary="The rows to annotate, with my answer to each")
async def list_rows(
    task_id: uuid.UUID,
    actor: ActorDep,
    service: AnnotationServiceDep,
    split: Annotated[str | None, Query(max_length=50)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    filter: Annotated[
        Literal["all", "todo", "done", "flagged"],
        Query(description="A table only: the rows I answered, or not yet; `flagged`: where I flagged a cell"),
    ] = "all",
    sort: Annotated[str | None, Query(max_length=255, description="A table only: the column to sort by")] = None,
    descending: Annotated[bool, Query()] = False,
) -> RowsOut:
    page = await service.rows(
        actor, task_id, split=split, offset=offset, limit=limit, filter=filter, sort=sort, descending=descending
    )
    return RowsOut.of(page)


@router.put(
    "/api/tasks/{task_id}/rows/{split}/{row_index}/annotation",
    summary="Answer a row (or change my answer): the same call twice changes nothing",
    description="One answer per person and per row. The answer keeps the version of the dataset it was given on. "
    "With `proposal_id`, the answer is about a proposal of a model: the server says whether it was kept or corrected.",
)
async def put_answer(
    task_id: uuid.UUID,
    split: str,
    row_index: int,
    data: AnswerIn,
    actor: ActorDep,
    service: AnnotationServiceDep,
) -> AnswerOut:
    body = AnswerBody(
        label_id=data.label_id,
        reason=data.reason,
        spans=AnswerOut.span_inputs(data.spans),
        pairs=AnswerOut.pair_inputs(data.pairs),
        cells=AnswerOut.cell_inputs(data.cells),
        value=Decimal(str(data.value)) if data.value is not None else None,
        labels=data.labels,
        captions=data.captions,
        objects=AnswerOut.object_inputs(data.objects),
        keypoints=AnswerOut.keypoint_inputs(data.keypoints),
        regions=AnswerOut.region_inputs(data.regions),
    )
    view = await service.answer(
        actor,
        task_id,
        split,
        row_index,
        body=body,
        status=data.status,
        proposal_id=data.proposal_id,
        decision_ms=data.decision_ms,
    )
    return AnswerOut.of(view)


@router.delete(
    "/api/tasks/{task_id}/rows/{split}/{row_index}/annotation",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Take back my answer to a row",
)
async def delete_answer(
    task_id: uuid.UUID, split: str, row_index: int, actor: ActorDep, service: AnnotationServiceDep
) -> Response:
    await service.take_back(actor, task_id, split, row_index)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/tasks/{task_id}/progress", summary="How far the annotation is")
async def get_progress(task_id: uuid.UUID, actor: ActorDep, service: AnnotationServiceDep) -> ProgressOut:
    return ProgressOut.of(await service.progress(actor, task_id))


@router.get(
    "/api/tasks/{task_id}/export",
    summary="Export the answers on the images of a task",
    description="Only the people who can edit the dataset. The server makes the file from the answers it holds: one "
    "answer for each image (the first one given, or the one of `annotator`), only the ones submitted on the image as "
    "it is now. Coordinates are in pixels where the format asks for it. Formats by task: image_classification "
    "`parquet` or `jsonl`; image_caption and image_vqa `jsonl`; image_detection `coco`, `yolo` or `voc`; "
    "image_segmentation `coco` or `masks` (PNG, 0 is the background); image_polyline `geojson`; image_keypoints "
    "`coco`. The first one is the default. A format of several files comes as a zip.",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {}}, "description": "The file"}},
)
async def export_task(
    task_id: uuid.UUID,
    actor: ActorDep,
    service: AnnotationExportServiceDep,
    format: Annotated[str | None, Query(max_length=20)] = None,
    annotator: Annotated[str | None, Query(max_length=255, description="Only the answers of this person")] = None,
) -> Response:
    made = await service.export(actor, task_id, format, annotator)
    return Response(
        made.data,
        media_type=made.content_type,
        headers={"Content-Disposition": f'attachment; filename="{made.filename}"'},
    )
