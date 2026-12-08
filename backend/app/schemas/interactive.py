import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.preannotation import ClaimImageOut
from app.services.interactive import MAX_CLICKS, Availability, ClaimedCall, Click, Prompt, Suggestion

Fraction = Annotated[float, Field(ge=0, le=1)]


class ClickIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: Fraction = Field(description="Across the image, from 0 (left) to 1 (right)")
    y: Fraction = Field(description="Down the image, from 0 (top) to 1 (bottom)")
    positive: bool = Field(True, description="On the object (true), or off it, where the outline must not go (false)")


class SuggestIn(BaseModel):
    """What the person points at: clicks and/or a box, as fractions of the image."""

    model_config = ConfigDict(extra="forbid")

    points: list[ClickIn] = Field(default_factory=list, max_length=MAX_CLICKS)
    box: Annotated[list[Fraction], Field(min_length=4, max_length=4)] | None = Field(
        None, description="`[x1, y1, x2, y2]`: the first corner is the top left one"
    )
    label_id: uuid.UUID | None = Field(None, description="The label the shape will have, when the person chose one")

    def to_prompt(self) -> Prompt:
        box = (self.box[0], self.box[1], self.box[2], self.box[3]) if self.box else None
        return Prompt([Click(p.x, p.y, p.positive) for p in self.points], box, self.label_id)


class SuggestOut(BaseModel):
    points: list[tuple[float, float]] = Field(description="The polygon, as fractions of the image")
    label_id: uuid.UUID | None = Field(description="The label asked for, if any")
    preannotator: str = Field(description="`owner/name` of the one that gave it")

    @classmethod
    def of(cls, s: Suggestion) -> "SuggestOut":
        return cls(points=s.points, label_id=s.label_id, preannotator=s.preannotator)


class InteractiveOut(BaseModel):
    available: bool = Field(description="A preannotator that is there can outline this task from a click")
    preannotator: str | None

    @classmethod
    def of(cls, a: Availability) -> "InteractiveOut":
        return cls(available=a.available, preannotator=a.preannotator)


class CallTaskOut(BaseModel):
    id: uuid.UUID
    type: str
    config: dict[str, Any]


class CallLabelOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str = ""


class CallOut(BaseModel):
    """A call for a preannotator: one image and what the person points at. Without a call, `id` is null."""

    id: uuid.UUID | None
    expires_at: datetime | None = Field(description="Answer before: after it the person has stopped waiting")
    task: CallTaskOut | None
    labels: list[CallLabelOut]
    image: ClaimImageOut | None
    prompt: SuggestIn | None

    @classmethod
    def of(cls, call: ClaimedCall | None) -> "CallOut":
        if call is None:
            return cls(id=None, expires_at=None, task=None, labels=[], image=None, prompt=None)
        raw = call.prompt
        return cls(
            id=call.id,
            expires_at=call.expires_at,
            task=CallTaskOut(id=call.task.id, type=call.task.type, config=dict(call.task.config)),
            labels=[
                CallLabelOut(id=label.id, name=label.name, description=label.description or "") for label in call.labels
            ],
            image=ClaimImageOut(**call.image.__dict__),
            prompt=SuggestIn(points=raw["points"], box=raw["box"], label_id=raw["label_id"]),
        )


class CallAnswerIn(BaseModel):
    """A polygon, or the reason why there is none."""

    model_config = ConfigDict(extra="forbid")

    points: list[Annotated[list[Fraction], Field(min_length=2, max_length=2)]] | None = Field(
        None, max_length=2000, description="The polygon: `[x, y]` points, as fractions of the image"
    )
    error: str | None = Field(None, max_length=500)
