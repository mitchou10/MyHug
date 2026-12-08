import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.config import settings
from app.routers.deps import ActorDep, InteractiveServiceDep, PreannotationQueueDep, PreannotatorServiceDep
from app.routers.preannotations import proposal_body
from app.schemas.interactive import CallAnswerIn, CallOut
from app.schemas.preannotation import ClaimIn, ClaimOut, ResultsIn, ResultsOut
from app.schemas.preannotator import PreannotatorIn, PreannotatorOut

router = APIRouter(prefix="/api/preannotators", tags=["preannotation"])


@router.get(
    "",
    summary="The preannotators I can use, with whether they are there",
    description="Mine; and, with `dataset` (one that I can edit), the ones others share that can read its data. "
    "`task_type` keeps those that answer that kind of task, `online` those that are (or are not) there: one that "
    "stopped is still listed, as offline.",
)
async def list_preannotators(
    actor: ActorDep,
    service: PreannotatorServiceDep,
    task_type: Annotated[str | None, Query(max_length=30)] = None,
    dataset: Annotated[str | None, Query(max_length=300, pattern=r"^[^/]+/[^/]+$", description="`owner/name`")] = None,
    online: Annotated[bool | None, Query()] = None,
) -> list[PreannotatorOut]:
    named = (dataset.split("/")[0], dataset.split("/")[1]) if dataset else None
    found = await service.list(actor, task_type=task_type, dataset=named, online=online)
    return [PreannotatorOut.of(view) for view in found]


@router.put(
    "/{owner}/{name}",
    summary="Register: say that I am here and what I can do",
    description="Only for its owner. The same call twice changes nothing; a call after a change replaces what it "
    "said, and brings back one that had left. The kinds of task are checked against the ones the platform has.",
)
async def register(
    owner: str, name: str, data: PreannotatorIn, actor: ActorDep, service: PreannotatorServiceDep
) -> PreannotatorOut:
    return PreannotatorOut.of(await service.register(actor, owner, name, data.to_input()))


@router.get("/{owner}/{name}", summary="One of my preannotators")
async def get_preannotator(owner: str, name: str, actor: ActorDep, service: PreannotatorServiceDep) -> PreannotatorOut:
    return PreannotatorOut.of(await service.get(actor, owner, name))


@router.post(
    "/{owner}/{name}/heartbeat",
    summary="Say that I am still there",
    description="To send every half minute or so: after a few missed ones the preannotator is offline. Refused "
    "(409) for one that left: register it again.",
)
async def heartbeat(owner: str, name: str, actor: ActorDep, service: PreannotatorServiceDep) -> PreannotatorOut:
    return PreannotatorOut.of(await service.heartbeat(actor, owner, name))


@router.delete(
    "/{owner}/{name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave: I am gone (doing it again changes nothing)",
    description="It is offline from now and stays listed, so that what people decided of its proposals keeps its name.",
)
async def leave(owner: str, name: str, actor: ActorDep, service: PreannotatorServiceDep) -> Response:
    await service.leave(actor, owner, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{owner}/{name}/claim",
    summary="Take the next batch of rows to do",
    description="Only for its owner; asking is a sign of life. Gives rows from the oldest run given to this "
    "preannotator that has some left, under a **lease**: send the results before `expires_at`, or the rows may go to "
    "another try (a row has a few). Each row carries its text, or its columns and cells, and the answer carries the "
    "labels of the task and the parameters of the run. Without work, `lease` is null and `items` is empty: ask again "
    "a little later.",
)
async def claim(owner: str, name: str, data: ClaimIn, actor: ActorDep, queue: PreannotationQueueDep) -> ClaimOut:
    return ClaimOut.of(await queue.claim(actor, owner, name, data.limit))


@router.post(
    "/{owner}/{name}/results",
    summary="Send what it made of a batch",
    description="The proposals (checked like any others: one that is not valid is told in `rejected` and its row "
    "failed) and the rows it could not do. A row of the lease that is in neither stays under its lease and is given "
    "again when it ends. The same call twice changes nothing. 409 when the lease ended and its rows went elsewhere, "
    "or when the run was stopped. 413 when what is sent is too big: send it in smaller batches.",
)
async def results(owner: str, name: str, data: ResultsIn, actor: ActorDep, queue: PreannotationQueueDep) -> ResultsOut:
    if len(data.model_dump_json()) > settings.PREANNOTATION_MAX_RESULT_BYTES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, "These results are too big: send them in smaller batches"
        )
    done = await queue.results(
        actor,
        owner,
        name,
        data.lease,
        [p.to_item(proposal_body(p)) for p in data.proposals],
        [f.to_failure() for f in data.failures],
    )
    return ResultsOut.of(done)


@router.post(
    "/{owner}/{name}/calls/claim",
    summary="Take the next interactive call: an image and what a person points at",
    description="Only for its owner (and it must have registered with `interactive`); asking is a sign of life. "
    "Waits a few seconds for a call. Without one, `id` is null: ask again at once. Each call carries the image (a "
    "signed address, as in a batch), the labels of the task and the prompt: clicks and a box, as fractions of the "
    "image. "
    "Answer at `/calls/{id}/answer` before `expires_at`: the person waits.",
)
async def claim_call(owner: str, name: str, actor: ActorDep, service: InteractiveServiceDep) -> CallOut:
    return CallOut.of(await service.claim(actor, owner, name))


@router.post(
    "/{owner}/{name}/calls/{call_id}/answer",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Answer an interactive call: a polygon, or why there is none",
    description="`points` is the polygon (at least 3 points, fractions of the image); `error` says why it could not. "
    "Refused (409) after the person stopped waiting, for a call not taken, or answered already.",
)
async def answer_call(
    owner: str, name: str, call_id: uuid.UUID, data: CallAnswerIn, actor: ActorDep, service: InteractiveServiceDep
) -> Response:
    points = None if data.points is None else [(p[0], p[1]) for p in data.points]
    await service.answer(actor, owner, name, call_id, points, data.error)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
