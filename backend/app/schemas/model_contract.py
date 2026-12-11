"""What a version of a model takes, what it gives and what can be set when calling it: a record the platform can read,
so that a version can be matched with a task, and a call built, without guessing."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.preannotator import ParamIn

# The kinds of value a field holds. A `table` has columns, a `series` is a time series.
FieldKind = Literal["text", "image", "audio", "video", "table", "number", "series"]
ValueType = Literal["text", "date", "number", "identifier", "amount"]
FieldName = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_.-]{0,49}$")]
# The kinds of task the platform knows: the same list as the tasks of a model.
TaskName = Annotated[str, Field(max_length=40)]
# A scalar: what a hyperparameter may be.
Scalar = str | int | float | bool | None


class ContractColumn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    type: ValueType = "text"


class ContractField(BaseModel):
    """One named input or output."""

    model_config = ConfigDict(extra="forbid")

    name: FieldName
    kind: FieldKind
    shape: list[int | None] | None = Field(
        None,
        max_length=8,
        description="The dimensions, `null` for one that varies: `[null, 224, 224, 3]`. Optional",
    )
    columns: list[ContractColumn] | None = Field(
        None, max_length=200, description="For a `table` only: its columns, with their kind of value"
    )
    note: str = Field("", max_length=300, description="A free note: a unit, a range, a language")


class ContractOutput(BaseModel):
    """What a version gives: fields, and for a model that answers a task, which task and what it can say."""

    model_config = ConfigDict(extra="forbid")

    fields: list[ContractField] = Field(default_factory=list, max_length=20)
    task: TaskName | None = Field(None, description="The kind of task it answers, as the tasks name it (`ner`, …)")
    labels: list[Annotated[str, Field(min_length=1, max_length=200)]] | None = Field(
        None, max_length=1000, description="The classes it can say; not for a regression"
    )
    value: ContractField | None = Field(None, description="For a regression: the form of its value (a unit in `note`)")


class ModelContract(BaseModel):
    """The contract of a version, set when the version is made and never changed after: a new contract is a new
    version."""

    model_config = ConfigDict(extra="forbid")

    input: list[ContractField] = Field(default_factory=list, max_length=20)
    output: ContractOutput = Field(default_factory=ContractOutput)
    params: list[ParamIn] = Field(
        default_factory=list, max_length=50, description="What a person may set when calling it: a contract"
    )


class TrainedOnIn(BaseModel):
    """A dataset a version was trained on."""

    model_config = ConfigDict(extra="forbid")

    dataset: Annotated[
        str,
        Field(
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$",
            max_length=201,
            description="`owner/name`",
        ),
    ]
    version: int | None = Field(None, ge=1, description="The version of the dataset: it must exist")
    split: str | None = Field(None, max_length=50)
    task: TaskName | None = Field(None, description="The kind of task whose answers it was trained on")
    annotation: str | None = Field(
        None,
        max_length=100,
        description="The name of the annotation (a task of the dataset) whose answers it was trained on: it must exist",
    )
    rows: int | None = Field(None, ge=0, le=10**12)
    role: Literal["train", "validation", "pretrain", "fine-tune"] = "train"


class TrainedOnOut(BaseModel):
    """A dataset a version was trained on. A private dataset that you cannot read has no name here: `dataset` is null
    and `private` is true, so that a version cannot give away that one exists."""

    dataset: str | None
    private: bool
    version: int | None
    split: str | None
    task: str | None
    # The annotation whose answers it was trained on, when it says so (its name; its dataset is `dataset`).
    annotation: str | None = None
    rows: int | None
    role: str


Hyperparameters = Annotated[
    dict[Annotated[str, Field(min_length=1, max_length=100)], Scalar],
    Field(max_length=100, description="What it was made with: a record, not a contract. Scalars, at most 100"),
]

__all__ = [
    "ContractColumn",
    "ContractField",
    "ContractOutput",
    "Hyperparameters",
    "ModelContract",
    "TrainedOnIn",
    "TrainedOnOut",
]
