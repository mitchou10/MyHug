import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import ColumnAnnotation
from app.schemas.dataset_schema import SchemaColumnOut
from app.services.column_annotations import ColumnBody, ColumnSummary

ValueType = Literal["text", "date", "number", "identifier", "amount"]
ShortText = Annotated[str, Field(max_length=500)]


class ColumnDescriptionIn(BaseModel):
    """What a person says a column is. A role is one of the labels of the task."""

    model_config = ConfigDict(extra="forbid")

    role_label_id: uuid.UUID | None = None
    value_type: ValueType = "text"
    formats: list[ShortText] = Field(default_factory=list, max_length=20)
    unit: str | None = Field(None, max_length=50)
    description: str = Field("", max_length=1000)
    proposal_id: uuid.UUID | None = Field(
        None,
        description="This description is about that proposal of a model. The server compares the two, says whether you "
        "kept or corrected it, and records your decision (once).",
    )
    decision_ms: int | None = Field(None, ge=0, le=3_600_000, description="How long you took on the column")

    def to_body(self) -> ColumnBody:
        return ColumnBody(self.role_label_id, self.value_type, tuple(self.formats), self.unit, self.description)


class ColumnDescriptionOut(BaseModel):
    column: str
    annotator: str
    annotator_username: str
    role_label_id: uuid.UUID | None
    value_type: str
    formats: list[str]
    unit: str | None
    description: str
    updated_at: datetime

    @classmethod
    def of(cls, c: ColumnAnnotation) -> "ColumnDescriptionOut":
        return cls(
            column=c.column_name,
            annotator=c.annotator,
            annotator_username=c.annotator_username,
            role_label_id=c.role_label_id,
            value_type=c.value_type,
            formats=c.formats,
            unit=c.unit,
            description=c.description,
            updated_at=c.updated_at,
        )


class ColumnSummaryOut(BaseModel):
    column: SchemaColumnOut = Field(description="The column as the schema of the dataset has it now")
    proposals: list[ColumnDescriptionOut]
    disagreements: list[str] = Field(description="The fields on which the proposals differ")

    @classmethod
    def of(cls, summary: ColumnSummary) -> "ColumnSummaryOut":
        return cls(
            column=SchemaColumnOut.of(summary.column),
            proposals=[ColumnDescriptionOut.of(p) for p in summary.proposals],
            disagreements=summary.disagreements,
        )


class ApplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    annotator: str = Field(min_length=1, max_length=255, description="Whose proposal becomes the schema of the column")
