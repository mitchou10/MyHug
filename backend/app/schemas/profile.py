from pydantic import BaseModel, ConfigDict

from app.version import VERSION


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # None while there is no photo; changes with every new one.
    avatar_version: int | None

    # The version of the backend that answers: shown next to the one of the frontend.
    backend_version: str = VERSION
