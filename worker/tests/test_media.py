import io
import json
import math
import shutil
import struct
import subprocess
import tempfile
import wave
from datetime import UTC, datetime, timedelta

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from tests.conftest import FakePlatform
from tests.test_copies import run
from worker import media, series, tables
from worker.errors import UnreadableFile

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


def wav(seconds: float = 2.0, rate: int = 8000, channels: int = 1, loud: float = 0.5) -> bytes:
    sink = io.BytesIO()
    with wave.open(sink, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        frames = b"".join(
            struct.pack("<h", int(32767 * loud * math.sin(2 * math.pi * 440 * i / rate))) * channels
            for i in range(int(seconds * rate))
        )
        out.writeframes(frames)
    return sink.getvalue()


@pytest.fixture(scope="session")
def video() -> bytes:
    """A second of a test picture, with a tone, as mp4."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is not installed")
    with tempfile.TemporaryDirectory() as folder:
        out = f"{folder}/clip.mp4"
        subprocess.run(  # noqa: S603
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=1",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:v", "libx264", "-c:a", "aac", "-shortest", out],
            check=True,
        )  # fmt: skip
        with open(out, "rb") as handle:
            return handle.read()


def on_disk(data: bytes):
    handle = tempfile.TemporaryFile()  # noqa: SIM115
    handle.write(data)
    handle.flush()
    return handle


# ---- looking into a file


@needs_ffmpeg
def test_a_sound_says_how_long_it_is_and_how_it_is_encoded() -> None:
    with on_disk(wav(2.0, 8000, 2)) as handle:
        found = media.probe("a.wav", handle)
    assert (round(found.duration_s, 2), found.sample_rate, found.channels, found.codec) == (2.0, 8000, 2, "pcm_s16le")
    assert (found.fps, found.width, found.height) == (None, None, None)


@needs_ffmpeg
def test_a_video_says_its_picture_and_its_rate(video: bytes) -> None:
    with on_disk(video) as handle:
        found = media.probe("a.mp4", handle)
    assert (round(found.duration_s), found.fps, found.width, found.height, found.codec) == (1, 25.0, 640, 360, "h264")
    assert (found.sample_rate, found.channels) == (44100, 1)  # its sound


@needs_ffmpeg
def test_a_file_that_is_neither_is_the_files_fault() -> None:
    with on_disk(b"this is not a sound") as handle, pytest.raises(UnreadableFile, match="notes.txt"):
        media.probe("notes.txt", handle)


# ---- the peaks


@needs_ffmpeg
def test_the_peaks_follow_the_loudness_in_levels_of_fewer_and_fewer() -> None:
    sound = wav(20.0, 8000, loud=0.5) + b""
    with on_disk(sound) as handle, tempfile.TemporaryFile() as target:
        info = media.peaks("a.wav", handle, target, 20.0)
        target.seek(0)
        data = target.read()
    assert data[:4] == b"MHPK"
    size = struct.unpack(">I", data[4:8])[0]
    header = json.loads(data[8 : 8 + size])
    body = data[8 + size :]
    counts = [level["count"] for level in header["levels"]]
    assert counts[0] == 20 * 8000 // 64 and counts == sorted(counts, reverse=True) and counts[-1] <= 512
    assert [level["samples_per_peak"] for level in header["levels"]][:2] == [64, 512]
    assert info["levels"] == header["levels"]
    low, high = struct.unpack("bb", body[:2])  # the first peak of the first level, a sine at half the volume
    assert low < -40 and high > 40 and (low, high) != (0, 0)
    last = header["levels"][-1]
    assert len(body) == sum(level["count"] * 2 for level in header["levels"]) and last["offset"] > 0


@needs_ffmpeg
def test_the_peaks_of_silence_are_flat() -> None:
    with on_disk(wav(1.0, loud=0.0)) as handle, tempfile.TemporaryFile() as target:
        media.peaks("a.wav", handle, target, 1.0)
        target.seek(0)
        data = target.read()
    size = struct.unpack(">I", data[4:8])[0]
    assert set(data[8 + size :]) == {0}


# ---- the light copy of a video


@needs_ffmpeg
def test_the_light_copy_of_a_video_is_at_most_480_high_with_a_short_gop(video: bytes) -> None:
    with on_disk(video) as handle:
        copy, info = media.proxy("a.mp4", handle)
    with copy:
        content = copy.read()
        copy.seek(0)
        found = media.probe("proxy.mp4", copy)
    assert (info["height"], info["width"], info["fps"]) == (360, 640, 25.0)  # not scaled up
    assert (found.codec, content[4:8]) == ("h264", b"ftyp") and content.index(b"moov") < content.index(b"mdat")


@needs_ffmpeg
def test_a_tall_video_is_scaled_down_to_480() -> None:
    with tempfile.TemporaryDirectory() as folder:
        out = f"{folder}/tall.mp4"
        subprocess.run(  # noqa: S603
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=1280x720:rate=10:duration=1",
                "-c:v",
                "libx264",
                out,
            ],
            check=True,
        )
        with open(out, "rb") as source, on_disk(source.read()) as handle:
            copy, info = media.proxy("tall.mp4", handle)
            copy.close()
    assert (info["width"], info["height"]) == (854, 480)


# ---- series


def csv(rows: list[str], header: str = "time,temp,note") -> bytes:
    return (header + "\n" + "\n".join(rows) + "\n").encode()


def described(path: str, data: bytes) -> dict:
    with on_disk(data) as handle:
        return series.describe(path, handle, tables.inspect(path, handle))


def test_a_series_with_a_regular_step_says_it() -> None:
    found = described("a.csv", csv([f"2026-01-01T{h:02d}:00:00Z,{h}.5,x" for h in range(5)]))
    assert found["time_column"] == "time" and found["value_columns"] == ["temp"]
    assert (found["start"], found["end"], found["freq"]) == (
        datetime(2026, 1, 1, tzinfo=UTC),
        datetime(2026, 1, 1, 4, tzinfo=UTC),
        "PT1H",
    )


def test_steps_are_written_as_iso_durations() -> None:
    steps = [{"days": 7}, {"minutes": 15}, {"hours": 1, "minutes": 30}, {"seconds": 0.5}, {"days": 1, "hours": 1}]
    assert [series.iso_duration(timedelta(**step)) for step in steps] == ["P7D", "PT15M", "PT1H30M", "PT0.5S", "PT25H"]


def test_a_step_that_changes_gives_no_frequency() -> None:
    found = described("a.csv", csv(["2026-01-01,1,x", "2026-01-02,2,x", "2026-01-04,3,x"]))
    assert (found["freq"] if "freq" in found else None) is None and found["end"].day == 4


def test_a_series_without_a_time_column_is_counted_by_its_points() -> None:
    found = described("a.csv", csv(["1,2", "3,4"], "a,b"))
    assert found == {"value_columns": ["a", "b"], "time_column": None}


def test_a_parquet_series_takes_its_timestamp_column() -> None:
    table = pa.table(
        {
            "when": pa.array([datetime(2026, 3, 1, h, tzinfo=UTC) for h in range(3)], pa.timestamp("us", "UTC")),
            "v": [1.0, 2.0, 3.0],
        }
    )
    sink = io.BytesIO()
    pq.write_table(table, sink)
    found = described("a.parquet", sink.getvalue())
    assert (found["time_column"], found["freq"], found["value_columns"]) == ("when", "PT1H", ["v"])


def test_a_file_with_no_numbers_has_nothing_to_draw() -> None:
    with pytest.raises(UnreadableFile, match="nothing to draw"):
        described("a.csv", csv(["2026-01-01,x"], "time,note"))


def test_a_time_that_is_not_a_date_is_the_files_fault() -> None:
    with pytest.raises(UnreadableFile, match="not a date"):
        described("a.csv", csv(["2026-01-01,1", "soon,2"], "time,v"))


def summary_of(values: list[float | None], columns: str = "v") -> tuple[dict, dict]:
    data = csv([f"{'' if v is None else v}" for v in values], columns)
    with on_disk(data) as handle, tempfile.TemporaryFile() as target:
        info = series.summarize("a.csv", handle, [columns], len(values), target)
        target.seek(0)
        return json.loads(target.read()), info


def test_the_summary_keeps_the_lowest_the_highest_and_the_mean_of_each_window() -> None:
    values = [float(i % 100) for i in range(640)]
    body, info = summary_of(values)
    first = body["levels"][0]
    assert first["window"] == 64 and len(first["entries"]["v"]) == 10
    low, high, mean, count = first["entries"]["v"][0]
    assert (low, high, count) == (0.0, 63.0, 64) and mean == pytest.approx(31.5)
    assert info == {"points": 640, "columns": ["v"], "levels": [{"window": 64}]}  # ten entries are enough


def test_the_summary_has_coarser_levels_for_a_long_series() -> None:
    body, _ = summary_of([float(i) for i in range(64 * 8 * 8 * 20)])  # 20 480 points, 320 windows... then more levels
    windows = [level["window"] for level in body["levels"]]
    assert windows[0] == 64 and all(b == a * 8 for a, b in zip(windows, windows[1:], strict=False))
    sizes = [len(level["entries"]["v"]) for level in body["levels"]]
    assert sizes == sorted(sizes, reverse=True) and sizes[-1] <= 1000


def test_a_window_without_numbers_is_empty_and_missing_values_are_not_counted() -> None:
    body, _ = summary_of([None] * 64 + [1.0, 3.0] + [None] * 62)
    first, second = body["levels"][0]["entries"]["v"]
    assert first == [None, None, None, 0] and second == [1.0, 3.0, 2.0, 2]


# ---- through the jobs


@needs_ffmpeg
def test_the_worker_reads_a_sound_and_says_how_long_it_is(platform: FakePlatform) -> None:
    from worker import tasks

    file = platform.add_file("a.wav", wav(1.0), rows=False)
    file["needs_media"] = True
    platform.to_read = [file]
    result = tasks.process_version.apply(args=["0f4b6c3e-5b49-4a4d-8f5f-5d6a7f9c1a11"])
    assert result.successful()
    body = platform.bodies[next(p for p in platform.bodies if p.endswith("/result"))]["files"][0]
    assert body["media"]["sample_rate"] == 8000 and round(body["media"]["duration_s"], 1) == 1.0


def test_the_worker_reads_a_file_as_a_series(platform: FakePlatform) -> None:
    from worker import tasks

    file = platform.add_file("a.csv", csv(["2026-01-01T00:00:00Z,1,x", "2026-01-01T00:15:00Z,2,y"]), rows=False)
    file["needs_series"] = True
    platform.to_read = [file]
    assert tasks.process_version.apply(args=["0f4b6c3e-5b49-4a4d-8f5f-5d6a7f9c1a11"]).successful()
    body = platform.bodies[next(p for p in platform.bodies if p.endswith("/result"))]["files"][0]
    assert body["series"] == {
        "value_columns": ["temp"], "time_column": "time", "start": "2026-01-01T00:00:00+00:00",
        "end": "2026-01-01T00:15:00+00:00", "freq": "PT15M",
    }  # fmt: skip
    assert "rows" not in body  # it was not asked


def offer(platform: FakePlatform, kind: str, path: str, data: bytes) -> None:
    source = platform.add_file(path, data)
    platform.copy = {
        "id": "7a1b2c3d-0000-4000-8000-000000000001", "source_url": source["url"], "source_path": path,
        "source_size_bytes": len(data), "part_bytes": 5 * 1024**2, "kind": kind,
    }  # fmt: skip


def sent(platform: FakePlatform) -> bytes:
    return b"".join(platform.uploaded[n] for n in sorted(platform.uploaded))


def result_body(platform: FakePlatform) -> dict:
    return platform.bodies[next(p for p in platform.bodies if p.endswith("/result"))]


@needs_ffmpeg
def test_the_peaks_of_a_sound_are_sent_and_described(platform: FakePlatform) -> None:
    offer(platform, "peaks", "a.wav", wav(3.0))
    assert run().result == "ready"
    assert sent(platform)[:4] == b"MHPK"
    body = result_body(platform)
    assert body["rows"] == 0 and body["info"]["sample_rate"] == 8000 and round(body["info"]["duration"]) == 3


@needs_ffmpeg
def test_the_light_copy_of_a_video_is_sent_and_described(platform: FakePlatform, video: bytes) -> None:
    offer(platform, "proxy", "a.mp4", video)
    assert run().result == "ready"
    assert sent(platform)[4:8] == b"ftyp" and result_body(platform)["info"]["height"] == 360


def test_the_summary_of_a_series_is_sent_and_described(platform: FakePlatform) -> None:
    offer(platform, "summary", "a.csv", csv([f"2026-01-01T00:{m:02d}:00Z,{m},x" for m in range(60)]))
    assert run().result == "ready"
    assert json.loads(sent(platform))["levels"][0]["entries"]["temp"][0][:2] == [0.0, 59.0]
    assert result_body(platform)["info"]["columns"] == ["temp"]


@needs_ffmpeg
def test_a_sound_that_cannot_be_decoded_fails_the_copy_with_the_reason(platform: FakePlatform) -> None:
    offer(platform, "peaks", "bad.wav", b"RIFF----not really")
    assert run().result == "failed"
    assert "bad.wav" in platform.bodies[next(p for p in platform.bodies if p.endswith("/failure"))]["error"]
