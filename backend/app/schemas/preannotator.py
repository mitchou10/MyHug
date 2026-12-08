from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.dataset import MODALITIES
from app.services.preannotators import MAX_BATCH, ParamInput, PreannotatorInput, PreannotatorView

Modality = Literal[MODALITIES]  # ty: ignore[invalid-type-form]


class ParamIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=50, description="Lower case letters, digits and _, starting with a letter")
    type: Literal["string", "integer", "number", "boolean", "choice"]
    default: str | int | float | bool | None = None
    min: float | None = Field(None, allow_inf_nan=False)
    max: float | None = Field(None, allow_inf_nan=False)
    choices: list[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=50)
    description: str = Field("", max_length=500)


class ParamOut(BaseModel):
    name: str
    type: str
    default: Any
    min: float | None
    max: float | None
    choices: list[str]
    description: str


class PreannotatorIn(BaseModel):
    """What a preannotator says of itself when it registers."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field("", max_length=100)
    description: str = Field("", max_length=1000)
    task_types: list[str] = Field(
        min_length=1, max_length=40, description="The kinds of task it answers, as the tasks name them (`ner`, …)"
    )
    modalities: list[Modality] = Field(
        default_factory=list, description="The kinds of data it reads. Empty: any of the ones its tasks read"
    )
    languages: list[Annotated[str, Field(max_length=20)]] = Field(default_factory=list, max_length=50)
    max_batch: int = Field(100, ge=1, le=MAX_BATCH, description="The most items it takes at once")
    params: list[ParamIn] = Field(
        default_factory=list, max_length=50, description="What a person may set when it is asked to work"
    )
    shared: bool = Field(
        False, description="Usable by the people who can edit the dataset it is asked to work on, not only by its owner"
    )

    interactive: bool = Field(
        False,
        description="It also answers interactively: one image and one prompt (clicks, a box) at a time, a polygon back "
        "in a few seconds (`/api/preannotators/{owner}/{name}/calls/claim`). Only for `image_detection` and "
        "`image_segmentation`",
    )

    def to_input(self) -> PreannotatorInput:
        return PreannotatorInput(
            version=self.version,
            description=self.description,
            task_types=self.task_types,
            modalities=list(self.modalities),
            languages=self.languages,
            max_batch=self.max_batch,
            params=[ParamInput(p.name, p.type, p.default, p.min, p.max, p.choices, p.description) for p in self.params],
            shared=self.shared,
            interactive=self.interactive,
        )


class PreannotatorOut(BaseModel):
    owner: str
    name: str
    version: str
    description: str
    task_types: list[str]
    modalities: list[str]
    languages: list[str]
    max_batch: int
    params: list[ParamOut]
    shared: bool
    interactive: bool
    # Worked out from the last sign of life: there, and not left.
    online: bool
    left: bool
    registered_at: datetime
    last_seen_at: datetime

    @classmethod
    def of(cls, view: PreannotatorView) -> "PreannotatorOut":
        p = view.preannotator
        return cls(
            owner=p.owner,
            name=p.name,
            version=p.version,
            description=p.description,
            task_types=list(p.task_types),
            modalities=list(p.modalities),
            languages=list(p.languages),
            max_batch=p.max_batch,
            params=[ParamOut(**item) for item in p.params],
            shared=p.shared,
            interactive=p.interactive,
            online=view.online,
            left=p.left_at is not None,
            registered_at=p.registered_at,
            last_seen_at=p.last_seen_at,
        )
