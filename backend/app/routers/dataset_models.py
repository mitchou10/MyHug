from fastapi import APIRouter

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
    owner: str, name: str, actor: ActorDep, service: ModelVersionServiceDep
) -> list[ModelTrainedOnDatasetOut]:
    return [ModelTrainedOnDatasetOut.of(*row) for row in await service.models_trained_on(actor, owner, name)]
