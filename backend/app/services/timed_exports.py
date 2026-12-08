"""The files an export of the stretches of a sound, a video or a series is made of. Pure functions: they are given the
stretches (one list for each element, chosen by the service) and give back files. Times are in seconds; for a series,
a stretch goes from a place to a place, written as they are."""

import csv
import io
import json
from dataclasses import dataclass, field

# What each kind of task can be exported to: the first one is the default.
FORMATS: dict[str, tuple[str, ...]] = {
    "audio_segments": ("csv", "rttm", "json"),
    "audio_transcription": ("vtt", "srt", "rttm", "csv", "json"),
    "video_segments": ("csv", "json"),
    "timeseries_segments": ("csv", "json"),
}
# The formats that make a file for each element (the others make one file for all).
PER_ELEMENT = ("vtt", "srt")

File = tuple[str, bytes]


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    label: str | None = None
    track: str = ""
    text: str | None = None


@dataclass(frozen=True)
class Clip:
    """One element with the stretches chosen for it. `name` is its path (or the key of a series)."""

    split: str
    row_index: int
    name: str
    segments: list[Segment] = field(default_factory=list)


def _ordered(clip: Clip) -> list[Segment]:
    return sorted(clip.segments, key=lambda s: (s.start, s.end))


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name.rsplit("/", 1)[-1] else name


def _word(text: str | None) -> str:
    """A name in a format of columns separated by spaces: no space in it."""
    return "_".join((text or "").split()) or "NA"


def _stamp(seconds: float, sep: str) -> str:
    millis = round(seconds * 1000)
    hours, rest = divmod(millis, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    return f"{hours:02d}:{minutes:02d}:{rest // 1000:02d}{sep}{rest % 1000:03d}"


# ---- one file for all


def _rttm(clips: list[Clip]) -> bytes:
    """Rich Transcription Time Marked: `SPEAKER file 1 onset duration <NA> <NA> speaker <NA> <NA>`, the format that
    diarization is scored with. The label of a stretch is the speaker."""
    lines = [
        f"SPEAKER {_word(_stem(c.name))} 1 {s.start:.3f} {s.end - s.start:.3f} <NA> <NA> {_word(s.label)} <NA> <NA>\n"
        for c in clips
        for s in _ordered(c)
    ]
    return "".join(lines).encode()


def _csv(task_type: str, clips: list[Clip]) -> bytes:
    series = task_type.startswith("timeseries")
    spoken = task_type == "audio_transcription"
    head = ["series" if series else "file", "split", "start" if series else "onset", "end" if series else "offset"]
    head += ["label", "track"] + (["text"] if spoken else [])
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(head)
    for c in clips:
        for s in _ordered(c):
            row = [c.name, c.split, f"{s.start:g}", f"{s.end:g}", s.label or "", s.track]
            writer.writerow(row + ([s.text or ""] if spoken else []))
    return out.getvalue().encode()


def _json(task_type: str, clips: list[Clip]) -> bytes:
    spoken = task_type == "audio_transcription"
    rows = [
        {
            "file" if not task_type.startswith("timeseries") else "series": c.name,
            "split": c.split,
            "segments": [
                {
                    "start": s.start,
                    "end": s.end,
                    "label": s.label,
                    "track": s.track,
                    **({"text": s.text} if spoken else {}),
                }
                for s in _ordered(c)
            ],
        }
        for c in clips
    ]
    return json.dumps(rows, ensure_ascii=False, indent=2).encode()


# ---- one file for each element


def _cue_text(text: str, fmt: str) -> str:
    """A blank line ends a cue, so lines are kept one after the other; in WebVTT a few characters mean something."""
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if fmt == "vtt":
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text


def _cues(clip: Clip, fmt: str) -> bytes:
    sep = "." if fmt == "vtt" else ","
    out = ["WEBVTT\n\n"] if fmt == "vtt" else []
    number = 0
    for s in _ordered(clip):
        text = _cue_text(s.text or "", fmt)
        if not text:
            continue
        number += 1
        if fmt == "srt":
            out.append(f"{number}\n")
        out.append(f"{_stamp(s.start, sep)} --> {_stamp(s.end, sep)}\n")
        who = _cue_text(s.label or "", fmt).replace("\n", " ")
        # WebVTT names the speaker in a voice tag; SRT has no such thing, so it is written before the text.
        out.append((f"<v {who}>{text}" if fmt == "vtt" else f"{who}: {text}") if who else text)
        out.append("\n\n")
    return "".join(out).encode()


def build(task_type: str, fmt: str, clips: list[Clip]) -> list[File]:
    """The files of an export, in the format asked."""
    if fmt in PER_ELEMENT:
        return [(f"{c.name}.{fmt}", _cues(c, fmt)) for c in clips]
    if fmt == "rttm":
        return [("diarization.rttm", _rttm(clips))]
    if fmt == "json":
        return [("segments.json", _json(task_type, clips))]
    return [("segments.csv", _csv(task_type, clips))]
