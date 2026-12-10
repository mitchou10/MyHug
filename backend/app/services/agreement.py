"""How much annotators agree, and what their answers add up to. Pure functions: they are given the answers of the people
who answered one row (or all the rows of a task) and give back numbers. Nothing is read from the database here, and no
number is made up: what is not defined (one annotator, no variation at all) is `None`.

Six kinds of answer are known:

- `nominal`: one label (a classification, a label of a row). Agreement of a row: the share of the pairs of annotators
  that chose the same label. Of a task: Krippendorff's alpha, which works with any number of annotators and with rows
  that not everybody answered (Cohen's kappa is the same number for two annotators who all answered everything).
- `multi`: several labels. Each label is a yes or a no to its own question; the agreement of a row is the mean Jaccard
  index of the pairs, and alpha is counted over every (row, label) question.
- `interval`: a number. Agreement of a row: one minus the standard deviation over its largest possible value (half of
  the scale). Of a task: alpha with the distance of numbers.
- `regions` (stretches of time or of text): a label for each. Two stretches are the same if they overlap enough
  (intersection over union at least `threshold`); the agreement of two annotators is an F-measure where a pair counts
  for 1 when the labels are the same, 0 when they are not. `transcription` is the same, but a pair counts for what is
  left of the text after the word error rate (1 - WER) when the speaker is the same, 0 when it is not.
- `text`: texts written for a row (a translation, a summary). The agreement of two annotators is how alike their texts
  are: one minus the edit distance on words over the length of the longer text. When an annotator wrote several texts,
  each text is matched with the closest one of the other (both ways, then the mean). No label agreement is meant: it
  is a similarity."""

import statistics
from collections import Counter
from collections.abc import Hashable
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

NOMINAL, MULTI, INTERVAL, REGIONS, TRANSCRIPTION = "nominal", "multi", "interval", "regions", "transcription"
TEXT = "text"
KINDS = (NOMINAL, MULTI, INTERVAL, REGIONS, TRANSCRIPTION, TEXT)
DEFAULT_THRESHOLD = 0.5


@dataclass(frozen=True)
class Item:
    """A stretch an annotator marked: of a sound, a video, a series (seconds or places) or of a text (characters)."""

    start: float
    end: float
    label: Hashable | None = None
    track: int = 0
    text: str | None = None


@dataclass(frozen=True)
class Answer:
    """What one annotator said about one row. Only the field of the kind of the task is read."""

    annotator: str
    label: Hashable | None = None
    labels: frozenset[Hashable] = frozenset()
    value: float | None = None
    items: tuple[Item, ...] = ()
    texts: tuple[str, ...] = ()


@dataclass(frozen=True)
class Merged:
    """A stretch most of the annotators marked: its bounds are the medians of theirs, its label is the one most of them
    gave (the first of the task's order when it is a tie), and `votes` is how many of them marked it."""

    start: float
    end: float
    label: Hashable | None
    track: int
    text: str | None
    votes: int


@dataclass(frozen=True)
class Consensus:
    """What the answers to a row add up to. Only what the kind of the task says is filled in."""

    answers: int
    # `nominal` and `multi`: how many chose each label, and the label (or labels) most of them chose.
    votes: dict[Hashable, int] = field(default_factory=dict)
    label: Hashable | None = None
    labels: tuple[Hashable, ...] = ()
    # `interval`
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    # `regions` and `transcription`
    items: tuple[Merged, ...] = ()
    # `text`: the text of the annotators that is the closest to all the others.
    text: str | None = None


@dataclass(frozen=True)
class Judgement:
    """One row: how much its annotators agree (None when only one answered) and what they add up to."""

    agreement: float | None
    consensus: Consensus


@dataclass(frozen=True)
class Summary:
    """A task: the coefficient, how many rows it was counted on, and the mean agreement of the rows."""

    measure: str
    value: float | None
    rows: int
    mean_row_agreement: float | None
    wer: float | None = None


# ---- the distance of two stretches and of two texts


def iou(a: Item, b: Item) -> float:
    """Intersection over union of two stretches: 1 for the same, 0 when they do not touch."""
    inter = min(a.end, b.end) - max(a.start, b.start)
    if inter <= 0:
        return 0.0
    union = (a.end - a.start) + (b.end - b.start) - inter
    return inter / union if union > 0 else 0.0


def wer(reference: str, hypothesis: str) -> float:
    """The word error rate: the fewest words to add, remove or change to turn one text into the other, over the number
    of words of the first. Two empty texts are the same; an empty reference against words is 1."""
    ref, hyp = reference.split(), hypothesis.split()
    if not ref:
        return 0.0 if not hyp else 1.0
    row = list(range(len(hyp) + 1))
    for i, word in enumerate(ref, start=1):
        previous, row[0] = row[0], i
        for j, other in enumerate(hyp, start=1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (word != other))
    return row[len(hyp)] / len(ref)


def word_distance(a: str, b: str) -> float:
    """How far two texts are, from 0 (the same words) to 1: the edit distance on words over the longer text."""
    x, y = a.split(), b.split()
    if not x and not y:
        return 0.0
    row = list(range(len(y) + 1))
    for i, word in enumerate(x, start=1):
        previous, row[0] = row[0], i
        for j, other in enumerate(y, start=1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (word != other))
    return row[len(y)] / max(len(x), len(y))


def text_similarity(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    """How alike what two annotators wrote is, from 0 to 1: each text is matched with the closest of the other side,
    both ways, and the scores are averaged. Nothing written by both is the same; by one of them only is 0."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    ab = [max(1 - word_distance(x, y) for y in b) for x in a]
    ba = [max(1 - word_distance(y, x) for x in a) for y in b]
    return (sum(ab) + sum(ba)) / (len(ab) + len(ba))


# ---- Krippendorff's alpha


def alpha(units: list[list[Any]], *, interval: bool) -> float | None:
    """Krippendorff's alpha of the values given to units (a row, or a label of a row) by the annotators that answered
    it. A unit that only one annotator answered says nothing and is left out. None when nothing can be compared or
    when every value is the same (there is no disagreement to be measured against)."""
    units = [u for u in units if len(u) >= 2]
    total = sum(len(u) for u in units)
    if total < 2:
        return None

    def spread(values: list[Any]) -> float:
        """The sum of the distances (the square of the difference for numbers, 1 for two labels that differ) over every
        ordered pair of distinct places of a list."""
        if interval:
            return 2 * (len(values) * sum(v * v for v in values) - sum(values) ** 2)
        return len(values) ** 2 - sum(c * c for c in Counter(values).values())

    observed = sum(spread(u) / (len(u) - 1) for u in units) / total
    expected = spread([v for u in units for v in u]) / (total * (total - 1))
    if expected <= 0:
        return None
    return 1 - observed / expected


# ---- matching stretches


def _score(kind: str, a: Item, b: Item) -> float:
    if a.label != b.label:
        return 0.0
    if kind == TRANSCRIPTION:
        return 1 - min(1.0, wer(a.text or "", b.text or ""))
    return 1.0


def pair_f1(kind: str, a: tuple[Item, ...], b: tuple[Item, ...], threshold: float) -> float:
    """How much two annotators agree on a row, from 0 to 1: the stretches are paired one to one, the best pairs first
    (the ones that agree, then the ones that overlap most), and the F-measure is counted with the score of each pair."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    pairs = []
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            overlap = iou(x, y)
            if overlap >= threshold and overlap > 0:
                pairs.append((-_score(kind, x, y), -overlap, i, j))
    taken_a: set[int] = set()
    taken_b: set[int] = set()
    score = 0.0
    for minus_score, _, i, j in sorted(pairs):
        if i not in taken_a and j not in taken_b:
            taken_a.add(i)
            taken_b.add(j)
            score += -minus_score
    return 2 * score / (len(a) + len(b))


def mean_wer(a: tuple[Item, ...], b: tuple[Item, ...], threshold: float) -> list[float]:
    """The word error rate of the texts of the stretches two annotators paired (the same as in `pair_f1`)."""
    pairs = sorted(
        (-iou(x, y), i, j) for i, x in enumerate(a) for j, y in enumerate(b) if iou(x, y) >= threshold and iou(x, y) > 0
    )
    used_a: set[int] = set()
    used_b: set[int] = set()
    rates = []
    for _, i, j in pairs:
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
            rates.append(wer(a[i].text or "", b[j].text or ""))
    return rates


def _order(order: dict[Hashable, int], label: Hashable | None) -> int:
    return order.get(label, len(order)) if label is not None else len(order) + 1


def merge(
    kind: str, answers: list[Answer], threshold: float, order: dict[Hashable, int] | None = None
) -> tuple[Merged, ...]:
    """The stretches that most of the annotators who answered marked. The stretches of everybody are put in groups: one
    stretch of each annotator at most, each one overlapping the group enough (intersection over union with the median
    of the group at least `threshold`). A group that more than half of the annotators are in is kept."""
    order = order or {}
    people = len(answers)
    pool = sorted(((it, a.annotator) for a in answers for it in a.items), key=lambda p: (p[0].start, p[0].end, p[1]))
    groups: list[list[tuple[Item, str]]] = []
    for item, who in pool:
        for group in groups:
            if any(w == who for _, w in group):
                continue
            centre = Item(statistics.median(i.start for i, _ in group), statistics.median(i.end for i, _ in group))
            if iou(item, centre) >= threshold:
                group.append((item, who))
                break
        else:
            groups.append([(item, who)])
    kept = []
    for group in groups:
        if len(group) * 2 <= people:
            continue
        items = [i for i, _ in group]
        votes = Counter(i.label for i in items)
        label = min(votes, key=lambda lab: (-votes[lab], _order(order, lab)))
        texts = [i.text or "" for i in items if i.label == label] if kind == TRANSCRIPTION else []
        text = None
        if texts:
            text = min(texts, key=lambda t: (sum(wer(t, other) for other in texts), t))
        kept.append(
            Merged(
                start=statistics.median(i.start for i in items),
                end=statistics.median(i.end for i in items),
                label=label,
                track=Counter(i.track for i in items).most_common(1)[0][0],
                text=text,
                votes=len(group),
            )
        )
    return tuple(sorted(kept, key=lambda m: (m.start, m.end)))


# ---- one row


def judge(
    kind: str,
    answers: list[Answer],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    span: float | None = None,
    order: dict[Hashable, int] | None = None,
) -> Judgement:
    """How much the annotators of one row agree, and what they add up to. `span` is the width of the scale of a
    regression; `order` gives the place of each label in the task, to settle a tie the way the task lists them."""
    order = order or {}
    count = len(answers)
    pairs = list(combinations(answers, 2))
    if kind == NOMINAL:
        votes = Counter(a.label for a in answers if a.label is not None)
        top = min(votes, key=lambda lab: (-votes[lab], _order(order, lab)), default=None)
        agreement = sum(1 for a, b in pairs if a.label == b.label) / len(pairs) if pairs else None
        return Judgement(agreement, Consensus(count, dict(votes), label=top))
    if kind == MULTI:
        votes = Counter(lab for a in answers for lab in a.labels)
        chosen = tuple(sorted((lab for lab, n in votes.items() if n * 2 > count), key=lambda lab: _order(order, lab)))
        scores = [
            len(a.labels & b.labels) / len(a.labels | b.labels) if (a.labels | b.labels) else 1.0 for a, b in pairs
        ]
        agreement = sum(scores) / len(scores) if scores else None
        return Judgement(agreement, Consensus(count, dict(votes), labels=chosen))
    if kind == INTERVAL:
        numbers = [a.value for a in answers if a.value is not None]
        if not numbers:
            return Judgement(None, Consensus(count))
        deviation = statistics.pstdev(numbers)
        consensus = Consensus(count, mean=statistics.fmean(numbers), median=statistics.median(numbers), std=deviation)
        if len(numbers) < 2:
            return Judgement(None, consensus)
        agreement = max(0.0, 1 - deviation / (span / 2)) if span else (1.0 if deviation == 0 else None)
        return Judgement(agreement, consensus)
    if kind == TEXT:
        said = [a.texts[0] for a in answers if a.texts]
        close = min(said, key=lambda t: (sum(word_distance(t, o) for o in said), t), default=None)
        scores = [text_similarity(a.texts, b.texts) for a, b in pairs]
        return Judgement(sum(scores) / len(scores) if scores else None, Consensus(count, text=close))
    scores = [pair_f1(kind, a.items, b.items, threshold) for a, b in pairs]
    agreement = sum(scores) / len(scores) if scores else None
    return Judgement(agreement, Consensus(count, items=merge(kind, answers, threshold, order)))


# ---- a whole task


def summarize(
    kind: str,
    rows: list[list[Answer]],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    span: float | None = None,
    universe: list[Hashable] | None = None,
) -> Summary:
    """The coefficient of a task and the mean agreement of its rows, counted over the rows more than one annotator
    answered. `universe` is every label of the task (a `multi` task asks one question of each)."""
    compared = [r for r in rows if len(r) >= 2]
    judged = [judge(kind, r, threshold=threshold, span=span).agreement for r in compared]
    scores = [j for j in judged if j is not None]
    mean = sum(scores) / len(scores) if scores else None
    if kind == NOMINAL:
        value = alpha([[a.label for a in r if a.label is not None] for r in compared], interval=False)
        return Summary("krippendorff_alpha", value, len(compared), mean)
    if kind == MULTI:
        units = [[int(label in a.labels) for a in r] for r in compared for label in universe or []]
        return Summary("krippendorff_alpha", alpha(units, interval=False), len(compared), mean)
    if kind == INTERVAL:
        value = alpha([[a.value for a in r if a.value is not None] for r in compared], interval=True)
        return Summary("krippendorff_alpha", value, len(compared), mean)
    if kind == TEXT:
        return Summary("text_similarity", mean, len(compared), mean)
    errors = [
        w
        for r in compared
        if kind == TRANSCRIPTION
        for a, b in combinations(r, 2)
        for w in mean_wer(a.items, b.items, threshold)
    ]
    return Summary(
        "transcription_f1" if kind == TRANSCRIPTION else "region_f1",
        mean,
        len(compared),
        mean,
        wer=sum(errors) / len(errors) if errors else None,
    )
