import json
from pathlib import Path

import pytest

from app.services.tracking import Keyframe, box_at, frames

VECTORS = json.loads((Path(__file__).parents[3] / "frontend/src/lib/trackingVectors.json").read_text())


def track(name: str) -> list[Keyframe]:
    return [Keyframe(k["t"], tuple(k["box"]), k["outside"]) for k in VECTORS["tracks"][name]]


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda c: f"{c['track']}@{c['t']}")
def test_the_box_at_a_time_is_the_one_the_interface_draws(case: dict) -> None:
    found = box_at(track(case["track"]), case["t"])
    if case["box"] is None:
        assert found is None
    else:
        assert found == pytest.approx(case["box"])


def test_the_images_of_a_video_get_the_box_of_their_time() -> None:
    # 2 images per second for 4 seconds: the images 1 to 8 are at 0, 0.5, ... 3.5 s
    found = frames(track("two"), 2, 4)
    assert [n for n, _ in found] == list(range(1, 9))
    assert found[0][1] == pytest.approx((0, 0, 0.2, 0.2))
    assert found[2][1] == pytest.approx((0.1, 0.05, 0.35, 0.3))  # at 1 s
    left = frames(track("left"), 1, 8)  # images at 0..7 s: there from 1 s to before 3 s, and again from 6 s
    assert [n for n, _ in left] == [2, 3, 7, 8]
