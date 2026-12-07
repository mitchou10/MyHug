"""Looking into sounds and videos: how long they are and how they are encoded (`ffprobe`), the peaks of a sound for the
waveform, and a light copy of a video to annotate on (`ffmpeg`). The files are on the disk: never whole in memory.

A file is given as an open file: the programs read it through `/dev/fd/N`, so nothing is copied and nothing is named."""

import json
import struct
import subprocess
import tempfile
from array import array
from dataclasses import dataclass
from typing import IO, Any

from worker.config import settings
from worker.errors import UnreadableFile

# The peaks: a sound is read as mono at this rate; a peak is the lowest and the highest sample of a window; each level
# has 8 times fewer peaks than the one before, down to a few hundred.
PEAK_RATE = 8000
BASE_WINDOW = 64
LEVEL_FACTOR = 8
LAST_LEVEL_PEAKS = 512
PEAKS_MAGIC = b"MHPK"
# The light copy of a video: at most this high, with a key image often enough to move from image to image.
PROXY_HEIGHT = 480
PROXY_GOP = 15


@dataclass(frozen=True)
class Found:
    duration_s: float
    sample_rate: int | None = None
    channels: int | None = None
    codec: str | None = None
    fps: float | None = None
    width: int | None = None
    height: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {key: value for key, value in vars(self).items() if value is not None}


def _fd(handle: IO[bytes]) -> tuple[str, tuple[int, ...]]:
    handle.flush()
    return f"/dev/fd/{handle.fileno()}", (handle.fileno(),)


def _run(command: list[str], handle: IO[bytes], **options: Any) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(command, pass_fds=(handle.fileno(),), capture_output=True, **options)  # noqa: S603
    except FileNotFoundError:
        raise RuntimeError("ffmpeg is not installed in the worker") from None  # the job's fault, not the file's


def _rate(text: str | None) -> float | None:
    """A frame rate written `25/1` or `30000/1001`."""
    try:
        top, _, bottom = (text or "").partition("/")
        value = float(top) / float(bottom or 1)
    except (ValueError, ZeroDivisionError):
        return None
    return value if value > 0 else None


def probe(path: str, handle: IO[bytes]) -> Found:
    """How long a sound or a video is and how it is encoded. Raises UnreadableFile for a file that is neither."""
    name, _ = _fd(handle)
    done = _run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", name], handle, timeout=300
    )
    try:
        info = json.loads(done.stdout or b"{}")
    except ValueError:
        info = {}
    streams = info.get("streams") or []
    video = next(
        (s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if done.returncode != 0 or (video is None and audio is None):
        raise UnreadableFile(f"{path} is not a sound or a video that can be read")
    raw = (info.get("format") or {}).get("duration") or (video or audio or {}).get("duration")
    try:
        duration = float(str(raw))
    except ValueError:
        raise UnreadableFile(f"{path} has no duration") from None
    if duration < 0:
        raise UnreadableFile(f"{path} has no duration")
    sound = {
        "sample_rate": int(audio["sample_rate"]) if audio and audio.get("sample_rate") else None,
        "channels": int(audio["channels"]) if audio and audio.get("channels") else None,
    }
    if video is None:
        return Found(duration, codec=audio.get("codec_name") if audio else None, **sound)
    average, real = _rate(video.get("avg_frame_rate")), _rate(video.get("r_frame_rate"))
    # A rate that is not the same all along is not given: the times stay in seconds.
    steady = average is not None and real is not None and abs(average - real) / real < 0.01
    width, height = int(video.get("width") or 0) or None, int(video.get("height") or 0) or None
    turned = abs(int(float((video.get("tags") or {}).get("rotate", 0)))) % 180 == 90
    if turned:
        width, height = height, width
    return Found(
        duration,
        codec=video.get("codec_name"),
        fps=round(average, 4) if steady and average else None,
        width=width,
        height=height,
        **sound,
    )


# ---- the peaks of a sound


def _levels(base: array) -> list[array]:
    """From the peaks of the base level (min, max, min, max...), the levels of fewer and fewer peaks."""
    levels = [base]
    while len(levels[-1]) // 2 > LAST_LEVEL_PEAKS:
        last, merged = levels[-1], array("h")
        for start in range(0, len(last), 2 * LEVEL_FACTOR):
            window = last[start : start + 2 * LEVEL_FACTOR]
            merged.append(min(window[0::2]))
            merged.append(max(window[1::2]))
        levels.append(merged)
    return levels


def peaks(path: str, handle: IO[bytes], target: IO[bytes], duration: float | None = None) -> dict[str, Any]:
    """Writes the peaks of a sound to `target` and says what they hold. The sound is decoded as it goes (never whole),
    mixed down to one channel at a low rate: a window of 64 samples is one peak, a level has 8 times fewer than the
    one before. Raises UnreadableFile."""
    name, _ = _fd(handle)
    command = ["ffmpeg", "-v", "error", "-i", name, "-vn", "-ac", "1", "-ar", str(PEAK_RATE), "-f", "s16le", "-"]
    try:
        process = subprocess.Popen(  # noqa: S603
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=(handle.fileno(),)
        )
    except FileNotFoundError:
        raise RuntimeError("ffmpeg is not installed in the worker") from None
    assert process.stdout is not None and process.stderr is not None
    base, rest, window_bytes = array("h"), b"", BASE_WINDOW * 2
    while chunk := process.stdout.read(1 << 20):
        rest += chunk
        usable = len(rest) - len(rest) % window_bytes
        samples = array("h")
        samples.frombytes(rest[:usable])
        rest = rest[usable:]
        for start in range(0, len(samples), BASE_WINDOW):
            window = samples[start : start + BASE_WINDOW]
            base.append(min(window))
            base.append(max(window))
    if rest:  # the last window is shorter
        samples = array("h")
        samples.frombytes(rest[: len(rest) - len(rest) % 2])
        if samples:
            base.append(min(samples))
            base.append(max(samples))
    error = process.stderr.read()
    if process.wait() != 0 or not base:
        raise UnreadableFile(f"{path} cannot be decoded: {error.decode(errors='replace').strip()[:200]}")
    levels = _levels(base)
    offset, meta = 0, []
    for level in levels:
        meta.append(
            {"samples_per_peak": BASE_WINDOW * LEVEL_FACTOR ** len(meta), "count": len(level) // 2, "offset": offset}
        )
        offset += len(level)
    header = json.dumps({"version": 1, "sample_rate": PEAK_RATE, "duration": duration, "levels": meta}).encode()
    target.write(PEAKS_MAGIC + struct.pack(">I", len(header)) + header)
    for level in levels:  # a peak is one byte: the sample divided by 256
        target.write(bytes((v >> 8) & 0xFF for v in level))
    target.flush()
    return {"sample_rate": PEAK_RATE, "duration": duration, "levels": meta}


# ---- the light copy of a video


def proxy(path: str, handle: IO[bytes]) -> tuple[IO[bytes], dict[str, Any]]:
    """Makes the light copy of a video: at most 480 high, a key image every 15 images, the sound as AAC, the index at
    the start of the file so that it plays while it comes. Returns the copy, open on the disk, and what it holds.
    Raises UnreadableFile."""
    name, _ = _fd(handle)
    out = tempfile.NamedTemporaryFile(dir=settings.WORKER_TEMP_DIR or None, suffix=".mp4")  # noqa: SIM115
    command = [
        "ffmpeg", "-v", "error", "-y", "-i", name,
        "-vf", f"scale=-2:'min({PROXY_HEIGHT},ih)'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
        "-g", str(PROXY_GOP), "-keyint_min", str(PROXY_GOP), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", "-f", "mp4", out.name,
    ]  # fmt: skip
    done = _run(command, handle)
    if done.returncode != 0:
        out.close()
        raise UnreadableFile(f"{path} cannot be converted: {done.stderr.decode(errors='replace').strip()[:200]}")
    out.seek(0)
    found = probe(path, out)
    out.seek(0)
    return out, {"duration": found.duration_s, "fps": found.fps, "width": found.width, "height": found.height}
