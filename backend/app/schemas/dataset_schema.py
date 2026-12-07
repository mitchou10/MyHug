import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import DatasetColumn
from app.services.dataset_schema import ColumnEdit, Schema

ValueType = Literal["text", "date", "number", "identifier", "amount"]
ShortText = Annotated[str, Field(max_length=500)]


class SchemaColumnIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255, description="The column to describe, found by its name")
    value_type: ValueType = "text"
    formats: list[ShortText] = Field(default_factory=list, max_length=20)
    unit: str | None = Field(None, max_length=50)
    description: str = Field("", max_length=1000)
    role: str | None = Field(None, max_length=50)
    is_row_key: bool = Field(False, description="The key of the rows: at most one column")

    def to_edit(self) -> ColumnEdit:
        return ColumnEdit(
            self.name, self.value_type, tuple(self.formats), self.unit, self.description, self.role, self.is_row_key
        )


class SchemaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    columns: list[SchemaColumnIn] = Field(
        default_factory=list, max_length=1000, description="Only these columns change"
    )
    null_tokens: list[ShortText] | None = Field(
        None, description="What counts as a missing value, as written in the files"
    )


class SchemaColumnOut(BaseModel):
    id: uuid.UUID
    position: int
    name: str
    dtype: str
    value_type: str
    formats: list[str]
    unit: str | None
    description: str
    role: str | None
    is_row_key: bool

    @classmethod
    def of(cls, c: DatasetColumn) -> "SchemaColumnOut":
        return cls(
            id=c.id,
            position=c.position,
            name=c.name,
            dtype=c.dtype,
            value_type=c.value_type,
            formats=c.formats,
            unit=c.unit,
            description=c.description,
            role=c.role,
            is_row_key=c.is_row_key,
        )


class SchemaOut(BaseModel):
    version: int = Field(description="The version of the dataset the schema is of: the latest")
    columns: list[SchemaColumnOut]
    null_tokens: list[str]
    can_edit: bool

    @classmethod
    def of(cls, schema: Schema) -> "SchemaOut":
        return cls(
            version=schema.version.number,
            columns=[SchemaColumnOut.of(c) for c in schema.columns],
            null_tokens=schema.null_tokens,
            can_edit=schema.can_edit,
        )
