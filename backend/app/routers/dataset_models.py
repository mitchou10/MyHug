from typing import Annotated

from fastapi import APIRouter, Query

from app.routers.deps import ActorDep, ModelVersionServiceDep
from app.schemas.model import ModelTrainedOnDatasetOut

router = APIRouter(prefix="/api/datasets/{owner}/{name}", tags=["datasets"])


@router.get(
    "/models",
    summary="The models trained on this dataset",
    description="The versions of models that list this dataset, of the models you may see, the newest first. What "
    "was made with a dataset: the version of the dataset, the split and the rows each one was trained on.",
)
async def models_trained_on(
    owner: str,
    name: str,
    actor: ActorDep,
    service: ModelVersionServiceDep,
    annotation: Annotated[
        str | None,
        Query(max_length=100, description="Only the models trained on the answers of this annotation (a task)"),
    ] = None,
) -> list[ModelTrainedOnDatasetOut]:
    rows = await service.models_trained_on(actor, owner, name, annotation)
    return [ModelTrainedOnDatasetOut.of(*row) for row in rows]
