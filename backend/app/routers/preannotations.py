import uuid
from decimal import Decimal

from fastapi import APIRouter, Response, status

from app.routers.deps import ActorDep, InteractiveServiceDep, PreannotationQueueDep, PreannotationServiceDep
from app.schemas.annotation import AnswerOut
from app.schemas.interactive import InteractiveOut, SuggestIn, SuggestOut
from app.schemas.preannotation import (
    BatchIn,
    BatchOut,
    DecisionIn,
    FailedItemOut,
    RejectOut,
    RunIn,
    RunOut,
    RunPatch,
    StatsOut,
)
from app.services.annotations import AnswerBody, ColumnInput

router = APIRouter(tags=["preannotation"])


@router.get(
    "/api/tasks/{task_id}/interactive",
    summary="Whether a preannotator could outline from a click now",
    description="For a task of boxes or of outlines: true when a preannotator that is there answers interactively, is "
    "the person's or shared, and may read the data of the dataset. The screen shows its tool only then.",
)
async def interactive(task_id: uuid.UUID, actor: ActorDep, service: InteractiveServiceDep) -> InteractiveOut:
    return InteractiveOut.of(await service.availability(actor, task_id))


@router.post(
    "/api/tasks/{task_id}/rows/{split}/{row_index}/suggest",
    summary="A polygon from a click or a box, from a preannotator",
    description="The platform passes the call to a preannotator that answers interactively and gives back its polygon, "
    "or an error after a short deadline (504; 502 when it says it could not). **It is not a proposal**: nothing is "
    "stored for a model and nothing is counted; the polygon is a draft the person corrects and validates like a shape "
    "they drew. 409 when nobody is there, 429 past a number of calls a minute.",
)
async def suggest(
    task_id: uuid.UUID, split: str, row_index: int, data: SuggestIn, actor: ActorDep, service: InteractiveServiceDep
) -> SuggestOut:
    return SuggestOut.of(await service.suggest(actor, task_id, split, row_index, data.to_prompt()))


def proposal_body(data) -> AnswerBody:  # noqa: ANN001
    p = data.payload
    return AnswerBody(
        label_id=p.label_id,
        reason=p.reason,
        spans=AnswerOut.span_inputs(p.spans),
        pairs=AnswerOut.pair_inputs(p.pairs),
        cells=AnswerOut.cell_inputs(p.cells),
        value=Decimal(str(p.value)) if p.value is not None else None,
        labels=p.labels,
        captions=p.captions,
        objects=AnswerOut.object_inputs(p.objects),
        keypoints=AnswerOut.keypoint_inputs(p.keypoints),
        regions=AnswerOut.region_inputs(p.regions),
        tracks=AnswerOut.track_inputs(p.tracks),
        column=None
        if p.column is None
        else ColumnInput(
            p.column.name,
            p.column.role_label_id,
            p.column.value_type,
            tuple(p.column.formats),
            p.column.unit,
            p.column.description,
        ),
    )


@router.post(
    "/api/tasks/{task_id}/preannotations",
    status_code=status.HTTP_201_CREATED,
    summary="Open a run: a model sends its proposals, or a preannotator is given the rows of this task",
    description="Only the people who can edit the task's dataset. The platform runs no model. With `model`, whoever "
    "runs one sends what it predicted to `/api/preannotations/{id}/proposals`, in batches. With `preannotator` (one "
    "that is there and answers this kind of task) the platform chooses the rows, once, and the preannotator takes "
    "them by batches (`/api/preannotators/{owner}/{name}/claim`) and sends its results.",
)
async def start_run(
    task_id: uuid.UUID,
    data: RunIn,
    actor: ActorDep,
    service: PreannotationServiceDep,
    queue: PreannotationQueueDep,
) -> RunOut:
    if data.preannotator is not None:
        view = await queue.start(
            actor,
            task_id,
            preannotator=data.preannotator,
            params=data.params,
            selection=data.to_selection(),
            trained=(data.trained.model, data.trained.version) if data.trained else None,
        )
        return RunOut.of(view)
    assert data.model is not None
    view = await service.start(
        actor, task_id, model=data.model, version=data.version, expected=data.expected, params=data.params
    )
    return RunOut.of(view)


@router.get("/api/tasks/{task_id}/preannotations", summary="The runs of a task, the latest first")
async def list_runs(task_id: uuid.UUID, actor: ActorDep, service: PreannotationServiceDep) -> list[RunOut]:
    return [RunOut.of(view) for view in await service.runs(actor, task_id)]


@router.get("/api/tasks/{task_id}/preannotations/stats", summary="What people decided of each version of a model")
async def get_stats(task_id: uuid.UUID, actor: ActorDep, service: PreannotationServiceDep) -> StatsOut:
    return StatsOut.of(await service.stats(actor, task_id))


@router.get("/api/preannotations/{run_id}", summary="One run, with what was decided of its proposals")
async def get_run(run_id: uuid.UUID, actor: ActorDep, service: PreannotationServiceDep) -> RunOut:
    return RunOut.of(await service.get(actor, run_id))


@router.patch(
    "/api/preannotations/{run_id}",
    summary="Stop a run, resume it, or say it is done",
    description="A run takes proposals only while it is `running`. Proposals already sent stay.",
)
async def move_run(run_id: uuid.UUID, data: RunPatch, actor: ActorDep, service: PreannotationServiceDep) -> RunOut:
    return RunOut.of(await service.move(actor, run_id, data.status))


@router.get(
    "/api/preannotations/{run_id}/failures",
    summary="The rows of a run given to a preannotator that could not be done, with why",
    description="Only the people who can edit the task. The first 200, by split and row.",
)
async def failures(run_id: uuid.UUID, actor: ActorDep, service: PreannotationServiceDep) -> list[FailedItemOut]:
    return [FailedItemOut.of(i) for i in await service.failures(actor, run_id)]


@router.delete(
    "/api/preannotations/{run_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a run and its proposals",
    description="The answers people made stay, and so do their decisions and the statistics of the model.",
)
async def delete_run(run_id: uuid.UUID, actor: ActorDep, service: PreannotationServiceDep) -> Response:
    await service.delete(actor, run_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/preannotations/{run_id}/proposals",
    summary="Send a batch of proposals: the same call twice changes nothing",
    description="Up to 2000 per call. A row sent again replaces what the run said of it (unless somebody decided on "
    "it), so a batch that failed halfway is sent again whole. An item that is not valid is told in `rejected` and "
    "left out; the others are kept. Offsets and text are checked when a person validates the proposal.",
)
async def send_proposals(
    run_id: uuid.UUID, data: BatchIn, actor: ActorDep, service: PreannotationServiceDep
) -> BatchOut:
    items = [item.to_item(proposal_body(item)) for item in data.items]
    return BatchOut.of(await service.send(actor, run_id, items))


@router.post(
    "/api/proposals/{proposal_id}/accept",
    summary="Keep a proposal as it is: it becomes my answer",
)
async def accept_proposal(
    proposal_id: uuid.UUID, data: DecisionIn, actor: ActorDep, service: PreannotationServiceDep
) -> AnswerOut:
    return AnswerOut.of(await service.accept(actor, proposal_id, decision_ms=data.decision_ms))


@router.post(
    "/api/proposals/{proposal_id}/reject",
    summary="Reject a proposal: it is not shown to me again, and counts against the model",
)
async def reject_proposal(
    proposal_id: uuid.UUID, data: DecisionIn, actor: ActorDep, service: PreannotationServiceDep
) -> RejectOut:
    decision = await service.reject(actor, proposal_id, decision_ms=data.decision_ms)
    return RejectOut(proposal_id=decision.proposal_id)
