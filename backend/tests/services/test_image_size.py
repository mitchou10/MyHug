import struct
import zlib

import pytest

from app.services.image_size import size_of


def png(width: int, height: int) -> bytes:
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = b"IHDR" + header
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + chunk + struct.pack(">I", zlib.crc32(chunk))


def jpeg(width: int, height: int, *, before: bytes = b"") -> bytes:
    frame = b"\x08" + struct.pack(">HH", height, width) + b"\x03" + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    return b"\xff\xd8" + before + b"\xff\xc0" + struct.pack(">H", len(frame) + 2) + frame + b"\xff\xd9"


def webp_lossy(width: int, height: int) -> bytes:
    body = b"VP8 " + struct.pack("<I", 10) + b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", width, height)
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body


def webp_lossless(width: int, height: int) -> bytes:
    bits = (width - 1) | ((height - 1) << 14)
    body = b"VP8L" + struct.pack("<I", 5) + b"\x2f" + struct.pack("<I", bits)
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body + b"\x00" * 4


def webp_extended(width: int, height: int) -> bytes:
    body = (
        b"VP8X"
        + struct.pack("<I", 10)
        + b"\x00\x00\x00\x00"
        + (width - 1).to_bytes(3, "little")
        + (height - 1).to_bytes(3, "little")
    )
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body + b"\x00" * 8


@pytest.mark.parametrize(
    "data",
    [png(640, 480), jpeg(640, 480), webp_lossy(640, 480), webp_lossless(640, 480), webp_extended(640, 480)],
    ids=["png", "jpeg", "webp lossy", "webp lossless", "webp extended"],
)
def test_the_size_of_each_format_is_read_from_its_header(data: bytes) -> None:
    assert size_of(data) == (640, 480)


def test_a_jpeg_with_other_segments_before_its_frame_is_read() -> None:
    exif = b"\xff\xe1" + struct.pack(">H", 10) + b"Exif\x00\x00\x00\x00"
    assert size_of(jpeg(30, 20, before=exif)) == (30, 20)


@pytest.mark.parametrize("data", [b"", b"not an image", png(10, 10)[:20], jpeg(10, 10)[:8], b"GIF89a" + b"\x00" * 30])
def test_what_is_not_readable_has_no_size(data: bytes) -> None:
    assert size_of(data) is None


def test_an_image_without_pixels_has_no_size() -> None:
    assert size_of(png(0, 10)) is None
