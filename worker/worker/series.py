"""Reading a file as a time series: which column holds the time, from when to when, the step between two points when it
is always the same, which columns hold numbers; and its summary at several scales (the lowest, the highest and the mean
of each window), to draw a series of millions of points without reading it all.

The file is read as it goes. The values stay in the file: nothing here keeps them."""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, BinaryIO

import pyarrow as pa
import pyarrow.parquet as pq

from worker import tables
from worker.errors import UnreadableFile

TIME_NAMES = ("time", "timestamp", "datetime", "date", "ds", "t")
# The summary: a window of 64 points is one entry, then 8 times fewer, down to a thousand at most.
BASE_WINDOW = 64
LEVEL_FACTOR = 8
LAST_LEVEL_ENTRIES = 1000
MOST_BASE_ENTRIES = 200_000
CHUNK_ROWS = 100_000


def _moment(value: Any) -> datetime | None:
    """A cell as a moment (UTC when it says none), or None when it is not one."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        moment = datetime(value.year, value.month, value.day)
    elif isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    else:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _cells(path: str, source: BinaryIO, names: list[str]) -> Iterator[list[Any]]:
    """The rows of the columns asked, as lists in this order, one by one."""
    kind = tables.suffix_of(path)
    if kind == tables.PARQUET:
        try:
            parquet = pq.ParquetFile(tables._binary(source))  # noqa: SLF001
            for batch in parquet.iter_batches(columns=names, batch_size=CHUNK_ROWS):
                for row in zip(*(batch.column(i).to_pylist() for i in range(len(names))), strict=True):
                    yield list(row)
        except (pa.ArrowException, OSError, ValueError):
            raise UnreadableFile(f"{path} is not a Parquet file") from None
    elif kind in (tables.CSV, tables.TSV):
        rows = tables.csv_rows(source, "\t" if kind == tables.TSV else ",", path)
        header = [name.strip() for name in next(rows, [])]
        where = [header.index(name) for name in names]
        for row in rows:
            yield [tables.convert_cell(row[i]) if i < len(row) else None for i in where]
    else:
        for item in tables.jsonl_objects(source, path):
            yield [item.get(name) for name in names]


def iso_duration(step: timedelta) -> str:
    """A step as an ISO 8601 duration: `P7D`, `PT1H`, `PT15M`, `PT0.5S`."""
    seconds = step.total_seconds()
    if seconds % 86400 == 0:
        return f"P{int(seconds // 86400)}D"
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    text = "PT"
    if hours:
        text += f"{int(hours)}H"
    if minutes:
        text += f"{int(minutes)}M"
    if secs:
        text += f"{int(secs) if secs == int(secs) else round(secs, 6)}S"
    return text


def describe(path: str, source: BinaryIO, info: tables.TableInfo) -> dict[str, Any]:
    """What a file says as a series. Raises UnreadableFile for a file that has nothing to draw."""
    names = [c.name for c in info.columns]
    time_column = next((c.name for c in info.columns if c.dtype == "datetime"), None)
    if time_column is None:
        for candidate in (n for n in names if n.strip().lower() in TIME_NAMES):
            first = next((row[0] for row in _cells(path, source, [candidate]) if row[0] not in (None, "")), None)
            if _moment(first) is not None:
                time_column = candidate
                break
    values = [c.name for c in info.columns if c.dtype in ("int", "float") and c.name != time_column]
    if not values:
        raise UnreadableFile(f"{path} has no column of numbers: nothing to draw")
    found: dict[str, Any] = {"value_columns": values, "time_column": time_column}
    if time_column is None:
        return found
    first = last = previous = None
    steps: set[timedelta] = set()
    for (cell,) in _cells(path, source, [time_column]):
        moment = _moment(cell)
        if moment is None:
            raise UnreadableFile(f"{path}: {cell!r} in the column {time_column} is not a date")
        first = moment if first is None or moment < first else first
        last = moment if last is None or moment > last else last
        if previous is not None and len(steps) < 2:
            steps.add(moment - previous)
        previous = moment
    found["start"], found["end"] = first, last
    if len(steps) == 1 and next(iter(steps)) > timedelta(0):
        found["freq"] = iso_duration(next(iter(steps)))
    return found


# ---- the summary at several scales


class _Windows:
    """The windows of one column: the lowest, the highest and the sum of what is in them, and how many numbers."""

    def __init__(self, size: int) -> None:
        self.size, self.held = size, 0
        self.low = self.high = None
        self.total, self.count = 0.0, 0
        self.entries: list[list[float | int | None]] = []

    def add(self, value: Any) -> None:
        if isinstance(value, int | float) and not isinstance(value, bool) and value == value:
            self.low = value if self.low is None or value < self.low else self.low
            self.high = value if self.high is None or value > self.high else self.high
            self.total += value
            self.count += 1
        self.held += 1
        if self.held == self.size:
            self.close()

    def close(self) -> None:
        if self.held:
            mean = self.total / self.count if self.count else None
            self.entries.append([self.low, self.high, mean, self.count])
        self.held, self.low, self.high, self.total, self.count = 0, None, None, 0.0, 0


def _coarser(entries: list[list[Any]]) -> list[list[Any]]:
    out = []
    for start in range(0, len(entries), LEVEL_FACTOR):
        group = [e for e in entries[start : start + LEVEL_FACTOR] if e[3]]
        if not group:
            out.append([None, None, None, 0])
            continue
        count = sum(e[3] for e in group)
        out.append([min(e[0] for e in group), max(e[1] for e in group), sum(e[2] * e[3] for e in group) / count, count])
    return out


def summarize(path: str, source: BinaryIO, columns: list[str], points: int, target: BinaryIO) -> dict[str, Any]:
    """Writes the summary of the columns of a series to `target` (JSON) and says what it holds. Each entry is
    `[lowest, highest, mean, how many numbers]` for a window of the series, and each level has 8 times fewer entries
    than the one before, down to a thousand at most."""
    size = BASE_WINDOW
    while points / size > MOST_BASE_ENTRIES:
        size *= LEVEL_FACTOR
    windows = {name: _Windows(size) for name in columns}
    for row in _cells(path, source, columns):
        for name, value in zip(columns, row, strict=True):
            windows[name].add(value)
    for window in windows.values():
        window.close()
    levels, current = [], {name: w.entries for name, w in windows.items()}
    while True:
        levels.append({"window": size * LEVEL_FACTOR ** len(levels), "entries": current})
        if max((len(e) for e in current.values()), default=0) <= LAST_LEVEL_ENTRIES:
            break
        current = {name: _coarser(e) for name, e in current.items()}
    target.write(json.dumps({"version": 1, "points": points, "columns": columns, "levels": levels}).encode())
    target.flush()
    return {"points": points, "columns": columns, "levels": [{"window": level["window"]} for level in levels]}
