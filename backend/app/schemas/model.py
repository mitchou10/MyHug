import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.config import settings
from app.models import ModelFile
from app.repositories.models import ModelRow
from app.schemas.dataset import Modality, Slug, Tag, UploadFileIn, Visibility, _distinct
from app.schemas.evaluation import HeadlineOut
from app.schemas.model_contract import Hyperparameters, ModelContract, TrainedOnIn, TrainedOnOut
from app.services.code_reference import tree_url
from app.services.model_calls import CallView
from app.services.model_serving import EndpointView
from app.services.model_versions import VersionView
from app.services.models import ModelView

# What a model can do: the kinds of annotation task, the same as the datasets have.
Task = Literal[
    "classification",
    "ner",
    "qa",
    "regression",
    "row_label",
    "cell_review",
    "column_schema",
    "image_detection",
    "image_segmentation",
    "image_polyline",
    "image_keypoints",
    "image_classification",
    "image_caption",
    "image_vqa",
    "audio_classification",
    "audio_segments",
    "audio_transcription",
    "audio_caption",
    "video_classification",
    "video_segments",
    "video_tracking",
    "video_caption",
    "timeseries_classification",
    "timeseries_segments",
    "timeseries_caption",
    "text_to_text",
    "preference",
    "image_rating",
    "audio_rating",
    "video_rating",
    "timeseries_rating",
]
Role = Literal["reader", "maintainer"]
Library = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
Language = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
# The address of a dataset: `owner/name`.
DatasetAddress = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*$", max_length=201)
]


class ModelIn(BaseModel):
    """A model to create. Its address is `{your name}/{name}`; the name, tasks and inputs can never be changed."""

    model_config = ConfigDict(extra="forbid")

    name: Slug
    description: str = Field("", max_length=1000)
    tasks: list[Task] = Field(min_length=1, max_length=10)
    inputs: list[Modality] = Field(min_length=1, max_length=6)
    library: Library = ""
    languages: list[Language] = Field(default_factory=list, max_length=50)
    license: str = Field("", max_length=100)
    tags: list[Tag] = Field(default_factory=list, max_length=20)
    visibility: Visibility = "public"
    card: str = Field("", max_length=100_000)
    code_url: str | None = Field(None, max_length=512, description="A GitHub or GitLab address")
    parameters: int | None = Field(None, ge=0)

    _distinct_all = field_validator("tasks", "inputs", "languages", "tags")(_distinct)


class ModelChange(BaseModel):
    """What to change: the fields that are not sent stay as they are, and at least one is needed. `code_url` and
    `parameters` can be sent as null to take them off."""

    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(None, max_length=1000)
    library: Library | None = None
    languages: list[Language] | None = Field(None, max_length=50)
    license: str | None = Field(None, max_length=100)
    tags: list[Tag] | None = Field(None, max_length=20)
    visibility: Visibility | None = None
    allow_external_runtimes: bool | None = Field(
        None,
        description="Let a program that somebody who cannot edit this model runs serve it. The inputs of the calls go "
        "to that person. Off by default; turning it off stops what such a program takes from the next call on",
    )
    card: str | None = Field(None, max_length=100_000)
    code_url: str | None = Field(None, max_length=512)
    parameters: int | None = Field(None, ge=0)
    confirm_private_training: bool | None = Field(
        None,
        description="Say yes to make public a model that was trained on a private dataset (it is refused otherwise)",
    )

    _distinct_all = field_validator("languages", "tags")(lambda v: None if v is None else _distinct(v))

    @model_validator(mode="after")
    def something_to_change(self) -> "ModelChange":
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        if any(getattr(self, field) is None for field in self.model_fields_set - {"code_url", "parameters"}):
            raise ValueError("A field that is sent cannot be null")
        return self


class ModelSummaryOut(BaseModel):
    """A line of the list: no card."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner: str
    name: str
    description: str
    tasks: list[str]
    inputs: list[str]
    library: str
    languages: list[str]
    license: str
    tags: list[str]
    visibility: Visibility
    allow_external_runtimes: bool = False
    code_url: str | None
    parameters: int | None
    # The datasets its versions were trained on that you may know of (a private one you cannot read is not named).
    trained_on: list[str] = Field(default_factory=list)
    # Whether a program that serves it is there, and which versions the ones that are there serve.
    online: bool = False
    served_versions: list[int] = Field(default_factory=list)
    # Whether it has any program registered, there or not: a model with none is neither online nor offline.
    has_runtimes: bool = False
    downloads: int
    likes: int = Field(validation_alias="likes_count")
    liked: bool = False
    # What the latest version holds: 0 for a model with no version.
    version: int
    size_bytes: int
    created_by: str
    created_by_username: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_row(cls, row: ModelRow) -> "ModelSummaryOut":
        return cls.model_validate(row.model).model_copy(
            update={
                "liked": row.liked,
                "trained_on": row.trained_on,
                "online": row.online,
                "served_versions": row.served,
                "has_runtimes": row.has_runtimes,
            }
        )


class ModelOut(ModelSummaryOut):
    card: str
    # Whether the person who asks may change or delete it.
    can_edit: bool = False
    # What can be tried here, for everybody: what the model takes and gives, never where it is. None: nothing to try.
    serving: "ServingOut | None" = None

    @classmethod
    def from_view(cls, view: ModelView) -> "ModelOut":
        serving = (
            ServingOut.model_validate({"kind": s.kind, "input": s.input_kind, "output": s.output_kind})
            if (s := view.serving)
            else None
        )
        return cls.model_validate(view.model).model_copy(
            update={
                "liked": view.liked,
                "can_edit": view.can_edit,
                "serving": serving,
                "trained_on": view.trained_on,
                "online": view.online,
                "served_versions": view.served,
                "has_runtimes": view.has_runtimes,
            }
        )


class MemberIn(BaseModel):
    role: Role


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    role: Role
    added_by: str
    created_at: datetime


class CodeIn(BaseModel):
    """The code a version points to: a repository on an allowed host (GitHub, GitLab), and where to start in it. Only a
    link: nothing is fetched or cloned when it is sent."""

    url: str = Field(max_length=512, description="`https://github.com/{owner}/{repository}`")
    ref: str | None = Field(None, max_length=255, description="A commit, a tag or a branch")
    ref_kind: Literal["commit", "tag", "branch", "unknown"] | None = Field(
        None, description="A commit is recognised by itself; a tag and a branch cannot be told apart"
    )
    path: str | None = Field(None, max_length=512, description="A folder of the repository")
    entrypoint: str | None = Field(None, max_length=512, description="The file that runs the model, `src/predict.py`")


class CodeOut(BaseModel):
    """The code reference as it was written, and what a worker found of it."""

    url: str
    ref: str | None
    ref_kind: str
    path: str | None
    entrypoint: str | None
    # The commit it was pinned to, once it is: never changed afterwards (a new commit makes a new version).
    sha: str | None
    # `unresolved` (not looked at yet), `resolving`, `pinned`, `unverified` (private or not found), `failed`.
    state: str
    error: str | None
    # The page of the code at the exact commit (and folder), only once it is pinned: built by the platform from the
    # checked parts of the address, never taken as written.
    tree_url: str | None = None


class ModelUploadIn(BaseModel):
    """The files of a version, announced before they are sent. `remove` takes paths out in the same version."""

    files: list[UploadFileIn] = Field(default_factory=list)
    remove: list[str] = Field(default_factory=list, max_length=1000)
    message: str = Field("", max_length=500)
    code: CodeIn | None = None
    label: str | None = Field(
        None, max_length=50, description="The author's name for the version (`1.2.0`, `rc1`), free in this model"
    )
    contract: ModelContract | None = Field(
        None, description="What it takes, gives and lets be set: set now, never changed (a new contract is a version)"
    )
    hyperparameters: Hyperparameters | None = None
    trained_on: list[TrainedOnIn] = Field(
        default_factory=list,
        max_length=50,
        description="The datasets it was trained on: each must exist, in the version said, and be readable by you",
    )


class CodeVersionIn(BaseModel):
    """A version that is only a link to the code, or, with no code, one that stands on an endpoint or on a program that
    serves it (`stands_on`): it then holds no file and needs a contract."""

    code: CodeIn | None = None
    stands_on: Literal["endpoint", "served"] | None = Field(
        None, description="For a version with no code and no file: what it stands on. Needs a `contract`"
    )
    message: str = Field("", max_length=500)
    label: str | None = Field(None, max_length=50)
    contract: ModelContract | None = None
    hyperparameters: Hyperparameters | None = None
    trained_on: list[TrainedOnIn] = Field(default_factory=list, max_length=50)


class ModelFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    path: str
    size_bytes: int
    # None until a worker has read a file that came in parts.
    sha256: str | None
    content_type: str


class ModelVersionOut(BaseModel):
    number: int
    # `pending` until a worker has read the files, then `ready` (or `failed`, and `error` says why).
    status: str
    error: str | None
    size_bytes: int
    message: str
    servable: bool
    # What it stands on: `weights` (files in our store), `code` (a repository), `endpoint` or `served` (author said).
    stands_on: str = "weights"
    # None for a version that has no code reference.
    code: CodeOut | None
    # Where it comes from, for a version a training made: the job, the dataset and its version, the rows, the seed, the
    # hyperparameters, the trainer; and, under `declared`, what the trainer says (time, hardware, energy), which the
    # platform could not see. None for a version somebody sent.
    provenance: dict[str, Any] | None = None
    # The author's name for it, unique in the model; the number is the platform's.
    label: str | None = None
    # What it takes, gives and lets be set when calling it. None for a version that did not say.
    contract: ModelContract | None = None
    # What it was made with (a record, not a contract).
    hyperparameters: dict[str, Any] | None = None
    # The datasets it was trained on, as links; a private one that you cannot read is not named.
    trained_on: list[TrainedOnOut] = Field(default_factory=list)
    # The metric that stands as its summary (a computed one, or one said by the author: `source` tells).
    headline: HeadlineOut | None = None
    created_by: str
    created_by_username: str
    created_at: datetime

    @classmethod
    def from_view(cls, view: VersionView) -> "ModelVersionOut":
        version = view.version
        code = (
            CodeOut(
                url=version.code_url,
                ref=version.code_ref,
                ref_kind=version.code_ref_kind,
                path=version.code_path,
                entrypoint=version.entrypoint,
                sha=version.code_sha,
                state=version.code_state,
                error=version.code_error,
                tree_url=tree_url(version.code_url, version.code_sha, version.code_path, settings.MODEL_CODE_HOSTS)
                if version.code_sha
                else None,
            )
            if version.code_url
            else None
        )
        return cls(
            number=version.number,
            status=version.status,
            error=version.error,
            size_bytes=version.size_bytes,
            message=version.message,
            servable=version.servable,
            stands_on=version.stands_on,
            code=code,
            provenance=version.provenance,
            label=version.label,
            contract=ModelContract.model_validate(version.contract) if version.contract else None,
            hyperparameters=version.hyperparameters,
            trained_on=[
                TrainedOnOut(
                    dataset=row.link.address if row.visible else None,
                    private=row.link.private,
                    version=row.link.dataset_version,
                    split=row.link.split,
                    task=row.link.task,
                    annotation=row.link.annotation if row.visible else None,
                    rows=row.link.rows,
                    role=row.link.role,
                )
                for row in view.datasets
            ],
            headline=HeadlineOut(
                evaluation=view.headline.id,
                metric=view.headline.headline,
                value=view.headline.results[view.headline.headline],
                task=view.headline.task,
                source=view.headline.source,  # ty: ignore[invalid-argument-type]
            )
            if view.headline and view.headline.headline in view.headline.results
            else None,
            created_by=version.created_by,
            created_by_username=version.created_by_username,
            created_at=version.created_at,
        )


class ModelTrainedOnDatasetOut(BaseModel):
    """A version of a model that was trained on a dataset."""

    model: str = Field(description="`owner/name` of the model")
    version: int
    label: str | None
    description: str
    tasks: list[str]
    dataset_version: int | None
    split: str | None
    task: str | None
    # The annotation whose answers it was trained on, when the version says so.
    annotation: str | None = None
    rows: int | None
    role: str
    created_at: datetime

    @classmethod
    def of(cls, model: Any, version: Any, link: Any) -> "ModelTrainedOnDatasetOut":
        return cls(
            model=f"{model.owner}/{model.name}",
            version=version.number,
            label=version.label,
            description=model.description,
            tasks=model.tasks,
            dataset_version=link.dataset_version,
            split=link.split,
            task=link.task,
            annotation=link.annotation,
            rows=link.rows,
            role=link.role,
            created_at=version.created_at,
        )


class ModelVersionDetailOut(ModelVersionOut):
    files: list[ModelFileOut]

    @classmethod
    def from_files(cls, view: VersionView, files: list[ModelFile]) -> "ModelVersionDetailOut":
        return cls(
            **ModelVersionOut.from_view(view).model_dump(), files=[ModelFileOut.model_validate(f) for f in files]
        )


# ---- where a model is tried

EndpointKind = Literal["mlflow", "custom"]
Output = Literal["labels", "boxes", "text", "values", "json", "image", "audio", "video"]


class ServingOut(BaseModel):
    """What a person who may read the model knows of how it is tried: no address, no login, no API."""

    kind: EndpointKind
    input: Modality
    output: Output


class ApiIn(BaseModel):
    """The API of a service that is not an MLflow server. The relay sends `POST {address}{path}` with the JSON
    `{input_field: <the input>}`, and gives back what is at `output_path` in the answer."""

    path: str = Field("/predict", max_length=200)
    input_field: str = Field("input", pattern=r"^[A-Za-z_][A-Za-z0-9_-]{0,63}$")
    output_path: str = Field(
        "",
        max_length=200,
        pattern=r"^[A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)*$",
        description="Keys, and numbers for the places in a list: `predictions.0.label`. Empty: the whole answer",
    )


class EndpointIn(BaseModel):
    """Where a model is served. `mlflow`: an MLflow model server (it must answer `/ping`). `custom`: a service of
    your own, with its `api`. The address must be on a server the administrators allow."""

    kind: EndpointKind
    url: str = Field(max_length=512)
    alias: str | None = Field(None, max_length=100, description="The alias it serves in the registry (`production`)")
    input_kind: Modality
    output_kind: Output
    api: ApiIn | None = None
    auth_header: str | None = Field(None, max_length=100, description="`Authorization`, `X-Api-Key`...")
    auth_value: str | None = Field(
        None,
        max_length=1000,
        description="Never read back. Send the header alone to keep the value that is already there",
    )


class EndpointOut(BaseModel):
    """For the editors. The value of the login is never here."""

    kind: EndpointKind
    url: str
    alias: str | None
    input_kind: Modality
    output_kind: Output
    api: ApiIn | None
    auth_header: str | None
    has_auth: bool
    # Whether an MLflow server answers right now. None for a service of your own: nothing is known of its API.
    available: bool | None
    updated_at: datetime

    @classmethod
    def from_view(cls, view: EndpointView) -> "EndpointOut":
        endpoint = view.endpoint
        return cls.model_validate(
            {
                "kind": endpoint.kind,
                "url": endpoint.url,
                "alias": endpoint.alias,
                "input_kind": endpoint.input_kind,
                "output_kind": endpoint.output_kind,
                "api": endpoint.api,
                "auth_header": endpoint.auth_header,
                "has_auth": bool(endpoint.auth_value),
                "available": view.available,
                "updated_at": endpoint.updated_at,
            }
        )


class PredictIn(BaseModel):
    input: Any = Field(
        description="What the model takes: a text, a list, an object... (at most 1 MiB). With a contract: an object "
        "with one value for each field of its input (a single field also takes the value alone)"
    )
    params: dict[str, Any] = Field(
        default_factory=dict, description="What the version lets be set (its `params`); the defaults fill the rest"
    )
    version: int | Annotated[str, StringConstraints(min_length=1, max_length=50)] | None = Field(
        None, description="A number, an alias (`production`) or `latest`. Only for a model that a program serves"
    )


class PredictOut(BaseModel):
    output: Any
    took_ms: int
    # The version that gave the answer and the call, when a program that serves the model answered.
    version: int | None = None
    call: uuid.UUID | None = None


class CallOut(BaseModel):
    """A call to a model: `queued` (no program took it yet), `running` (one has it), `done` or `failed`."""

    id: uuid.UUID
    status: str
    # The version that was asked for, worked out when the call was made.
    version: int
    output: Any = None
    error: str | None = None
    # What the platform measured: from the call to the answer, and from the last time a program took it to the answer.
    took_ms: int | None = None
    ran_ms: int | None = None
    created_at: datetime
    finished_at: datetime | None = None

    @classmethod
    def of(cls, view: CallView) -> "CallOut":
        c = view.call
        return cls(
            id=c.id,
            status=c.status,
            version=c.version_number,
            output=c.output,
            error=c.error,
            took_ms=c.took_ms,
            ran_ms=c.ran_ms,
            created_at=c.created_at,
            finished_at=c.finished_at,
        )


class ClaimedCallOut(BaseModel):
    """A call a runtime holds: the input to answer, under a lease its heartbeats renew."""

    id: uuid.UUID
    version: int
    input: Any
    params: dict[str, Any]
    lease_expires_at: datetime


class ClaimOut(BaseModel):
    calls: list[ClaimedCallOut]


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output: Any = Field(description="What the version gives: it must follow the output of its contract")


class FailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: str = Field(
        min_length=1, max_length=500, description="Why the call could not be answered: the caller reads it"
    )


ModelOut.model_rebuild()  # `serving` is defined after it
