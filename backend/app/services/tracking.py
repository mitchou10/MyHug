"""Where an object is in a video: the box of a track at a time, worked out from its keyframes. The rules are the ones
of the interface (`boxAt` in `frontend/src/lib/tracking.ts`), and both are tested with the same vectors
(`frontend/src/lib/trackingVectors.json`):

1. Before the first keyframe the object is not there.
2. Between two keyframes that are visible, the box moves in a straight line from one to the other.
3. After the last keyframe that is visible, the box stays where it was until the end of the video.
4. A keyframe that is `outside` says that the object left the frame: it is hidden from there until the next keyframe
   that is visible. Between a keyframe that is visible and one that is outside, the box stays where it was, and the
   object is hidden when the outside one is reached."""

from dataclasses import dataclass

Box = tuple[float, float, float, float]
EPSILON = 1e-6


@dataclass(frozen=True)
class Keyframe:
    t: float
    box: Box
    outside: bool = False


def box_at(keyframes: list[Keyframe], t: float) -> Box | None:
    """The box of a track at time `t` (seconds), or None when the object is not in the frame then."""
    frames = sorted(keyframes, key=lambda k: k.t)
    if not frames or t < frames[0].t - EPSILON:
        return None
    after = next((i for i, k in enumerate(frames) if k.t > t + EPSILON), None)
    a = frames[-1] if after is None else frames[after - 1]
    b = None if after is None else frames[after]
    if a.outside:
        return None
    if b is None or b.outside:
        return a.box
    f = (t - a.t) / (b.t - a.t)
    x1, y1, x2, y2 = (v + (w - v) * f for v, w in zip(a.box, b.box, strict=True))
    return x1, y1, x2, y2


def frames(keyframes: list[Keyframe], fps: float, duration: float) -> list[tuple[int, Box]]:
    """The box of a track on each image of a video: the numbers of the images (from 1) where the object is there, with
    its box. The image `n` is at time `(n - 1) / fps`, the way the interface places its keyframes."""
    found = []
    for n in range(1, int(duration * fps + EPSILON) + 1):
        box = box_at(keyframes, (n - 1) / fps)
        if box is not None:
            found.append((n, box))
    return found
