import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import JSONResponse

from app.config import settings
from app.routers.deps import ActorDep, ModelCallServiceDep, ModelServingDep
from app.schemas import EndpointIn, EndpointOut, PredictIn, PredictOut
from app.schemas.model import CallOut
from app.services.errors import InputRejected, InputTooLarge
from app.services.model_calls import CallView

router = APIRouter(prefix="/api/models/{owner}/{name}", tags=["model serving"])


async def read_limited(request: Request, limit: int) -> bytes:
    """The body of a request, read as it comes and refused as soon as it passes the limit: a huge body is never held."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise InputTooLarge
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise InputTooLarge
    return bytes(body)


@router.get("/endpoint", summary="Where a model is served (for the people who can edit it)")
async def get_endpoint(owner: str, name: str, actor: ActorDep, service: ModelServingDep) -> EndpointOut:
    return EndpointOut.from_view(await service.get(actor, owner, name))


@router.put(
    "/endpoint",
    summary="Say where a model is served: an MLflow server that answers, or a service with its API described",
)
async def set_endpoint(
    owner: str, name: str, data: EndpointIn, actor: ActorDep, service: ModelServingDep
) -> EndpointOut:
    return EndpointOut.from_view(await service.set(actor, owner, name, data.model_dump()))


@router.delete("/endpoint", status_code=status.HTTP_204_NO_CONTENT, summary="The model is not served any more")
async def delete_endpoint(owner: str, name: str, actor: ActorDep, service: ModelServingDep) -> Response:
    await service.delete(actor, owner, name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/predict",
    summary="Try a model: the input goes to the server that serves it, the output comes back",
    description="Everybody who can read the model may try it. The address of the server is never given. "
    "A program that serves the model and is there takes the call from a queue (`version` says which version: a number, "
    "an alias, `latest`); it waits for the answer up to `wait` seconds, and past it answers **202** with the call, "
    "which is read at `GET …/calls/{id}`; `wait=0` always gives the call. Without such a program, the endpoint is "
    "used. 409: the model is not there, or not served. 422: the input does not follow the contract. 502: the call "
    "failed. 503: its server does not answer. 504: it took too long. 413: more than 1 MiB. 429: too many tries.",
    responses={status.HTTP_202_ACCEPTED: {"model": CallOut, "description": "Not answered yet: the call to read later"}},
)
async def predict(
    owner: str,
    name: str,
    request: Request,
    actor: ActorDep,
    service: ModelServingDep,
    wait: Annotated[
        float | None,
        Query(ge=0, le=settings.MODEL_CALL_WAIT_MAX_SECONDS, description="Seconds to wait for the answer"),
    ] = None,
) -> PredictOut:
    raw = await read_limited(request, settings.SERVING_MAX_BODY_BYTES)
    try:
        data = PredictIn.model_validate_json(raw)
    except ValueError:
        raise InputRejected("Send a JSON object with an `input`") from None
    predicted = await service.predict(
        actor, owner, name, data.input, params=data.params, version=data.version, wait=wait
    )
    if isinstance(predicted, CallView):
        call = predicted.call
        if call.status != "done":
            return JSONResponse(  # ty: ignore[invalid-explicit-return]
                CallOut.of(predicted).model_dump(mode="json"), status_code=status.HTTP_202_ACCEPTED
            )
        return PredictOut(output=call.output, took_ms=call.took_ms or 0, version=call.version_number, call=call.id)
    return PredictOut(output=predicted.output, took_ms=predicted.took_ms)


@router.get(
    "/calls/{call_id}",
    summary="A call to a model: waiting, running, done or failed",
    description="For the person who made it and the people who can edit the model. The result is kept a short time: "
    "after it, the call is still there, with how long it took, but without its output.",
)
async def get_call(owner: str, name: str, call_id: uuid.UUID, actor: ActorDep, service: ModelCallServiceDep) -> CallOut:
    return CallOut.of(await service.get(actor, owner, name, call_id))
