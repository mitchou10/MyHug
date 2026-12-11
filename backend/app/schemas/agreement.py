import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.annotation import AnswerOut
from app.services.agreement import Consensus, Merged
from app.services.annotation_agreement import Disagreement, Disagreements, PreferenceStats, Report


class AgreementOut(BaseModel):
    """How much the annotators of a task agree, counted over the rows more than one of them answered."""

    measure: Literal["krippendorff_alpha", "region_f1", "transcription_f1", "text_similarity"]
    # 1 is a perfect agreement, 0 what chance would give. Null when nothing can be compared (one annotator, or every
    # answer the same so that there is nothing to tell apart).
    value: float | None
    rows_answered: int
    rows_compared: int
    rows_disagreeing: int
    annotators: int
    mean_row_agreement: float | None
    # Transcription: the mean word error rate of the texts that two annotators paired.
    wer: float | None
    # Stretches: how much two of them must overlap to be the same one.
    threshold: float | None

    @classmethod
    def of(cls, report: Report) -> "AgreementOut":
        return cls(**vars(report))


class VoteOut(BaseModel):
    label_id: uuid.UUID
    count: int


class MergedOut(BaseModel):
    """A stretch that more than half of the annotators marked."""

    start: float
    end: float
    label_id: uuid.UUID | None
    track: int
    text: str | None
    votes: int

    @classmethod
    def of(cls, merged: Merged) -> "MergedOut":
        return cls(
            start=merged.start,
            end=merged.end,
            label_id=merged.label,  # ty: ignore[invalid-argument-type]
            track=merged.track,
            text=merged.text,
            votes=merged.votes,
        )


class ConsensusOut(BaseModel):
    """What the answers to a row add up to: the label most of them chose, the mean of their numbers, the stretches most
    of them marked. Only what the kind of the task says is filled in."""

    answers: int
    votes: list[VoteOut]
    label_id: uuid.UUID | None
    labels: list[uuid.UUID]
    mean: float | None
    median: float | None
    std: float | None
    items: list[MergedOut]
    text: str | None = None

    @classmethod
    def of(cls, consensus: Consensus) -> "ConsensusOut":
        votes = sorted(consensus.votes.items(), key=lambda v: -v[1])
        return cls(
            answers=consensus.answers,
            votes=[VoteOut(label_id=label, count=n) for label, n in votes],  # ty: ignore[invalid-argument-type]
            label_id=consensus.label,  # ty: ignore[invalid-argument-type]
            labels=list(consensus.labels),  # ty: ignore[invalid-argument-type]
            mean=consensus.mean,
            median=consensus.median,
            std=consensus.std,
            items=[MergedOut.of(m) for m in consensus.items],
            text=consensus.text,
        )


class ReviewedOut(BaseModel):
    annotator: str
    answer: AnswerOut


class DisagreementOut(BaseModel):
    split: str
    row_index: int
    # 1 would be everybody agreeing: the rows come from the lowest.
    agreement: float
    consensus: ConsensusOut
    answers: list[ReviewedOut]

    @classmethod
    def of(cls, item: Disagreement) -> "DisagreementOut":
        return cls(
            split=item.split,
            row_index=item.row_index,
            agreement=item.agreement,
            consensus=ConsensusOut.of(item.consensus),
            answers=[
                ReviewedOut(annotator=r.given.annotator_username, answer=AnswerOut.of(r.view)) for r in item.answers
            ],
        )


class DisagreementsOut(BaseModel):
    total: int
    items: list[DisagreementOut]

    @classmethod
    def of(cls, found: Disagreements) -> "DisagreementsOut":
        return cls(total=found.total, items=[DisagreementOut.of(i) for i in found.items])


class SourceStatsOut(BaseModel):
    name: str = Field(description="The column that holds the outputs of this source")
    wins: int
    ties: int
    losses: int
    # A tie counts for half a win. Null when nothing was judged.
    win_rate: float | None


class PreferenceStatsOut(BaseModel):
    """How a preference was judged: computed by the platform from the answers submitted, never guessed."""

    answers: int
    rows: int
    # The better source first.
    sources: list[SourceStatsOut]
    # The better output was the one shown first / second, and how many answers said neither (a tie).
    first_wins: int
    second_wins: int
    ties: int

    @classmethod
    def of(cls, stats: PreferenceStats) -> "PreferenceStatsOut":
        return cls(
            answers=stats.answers,
            rows=stats.rows,
            sources=[
                SourceStatsOut(
                    name=x.name,
                    wins=x.wins,
                    ties=x.ties,
                    losses=x.losses,
                    win_rate=(x.wins + x.ties / 2) / (x.wins + x.ties + x.losses)
                    if x.wins + x.ties + x.losses
                    else None,
                )
                for x in stats.sources
            ],
            first_wins=stats.first_wins,
            second_wins=stats.second_wins,
            ties=stats.ties,
        )
