import asyncio
import threading
import uuid

import pytest

from myhug import Failed, Image, Preannotator
from tests.annotation_fake import NOW
from tests.test_preannotator import serve_it

SQUARE = [(0.2, 0.2), (0.6, 0.2), (0.6, 0.7), (0.2, 0.7)]


class Sam(Preannotator):
    name = "ada/sam"
    task_types = ("image_segmentation", "image_detection")
    modalities = ("image",)
    interactive = True

    def __init__(self) -> None:
        self.seen: list = []

    def predict(self, task, items):
        return [Failed("not in batches") for _ in items]

    def outline(self, task, image, prompt):
        self.seen.append((task.type, sorted(task.labels), image.width, prompt))
        if not prompt.positives and prompt.box is None:
            return Failed("nothing pointed at")
        if prompt.label == "bad":
            return [(0.1, 0.1), (0.9, 0.9)]  # two points: not a polygon
        if prompt.label == "boom":
            raise RuntimeError("out of memory")
        return SQUARE


def call(platform, **prompt) -> str:
    task = platform.annotation.add_task(type="image_segmentation", labels=("stop", "boom", "bad"))
    labels = {x["name"]: x["id"] for x in task["labels"]}
    asked = {"points": [], "box": None, "label_id": labels.get(prompt.pop("label", "")), **prompt}
    made = str(uuid.uuid4())
    platform.annotation.calls.append(
        {
            "id": made,
            "expires_at": NOW,
            "task": {"id": task["id"], "type": task["type"], "config": task["config"]},
            "labels": task["labels"],
            "image": {
                "path": "a.png",
                "url": "https://files.example.com/a.png?s=x",
                "content_type": "image/png",
                "width": 200,
                "height": 100,
            },
            "prompt": asked,
        }
    )
    return made


async def serve_until_answered(driver, platform, preannotator, ids: list[str]) -> None:
    stop = threading.Event() if driver.mode == "sync" else asyncio.Event()

    async def watch() -> None:
        while not all(i in platform.annotation.answers for i in ids):
            await asyncio.sleep(0.01)
        stop.set()

    await asyncio.wait_for(asyncio.gather(serve_it(driver, preannotator, stop=stop), watch()), 10)


async def test_it_says_it_is_interactive_and_answers_a_click_with_a_polygon(driver, platform) -> None:
    sam = Sam()
    made = call(platform, points=[{"x": 0.4, "y": 0.5, "positive": True}, {"x": 0.9, "y": 0.9, "positive": False}])
    await serve_until_answered(driver, platform, sam, [made])
    assert platform.annotation.registry["ada/sam"]["body"]["interactive"] is True
    assert platform.annotation.answers[made] == {"points": [list(p) for p in SQUARE]}
    kind, labels, width, prompt = sam.seen[0]
    assert (kind, width) == ("image_segmentation", 200) and "stop" in labels
    assert [(c.x, c.y, c.positive) for c in prompt.clicks] == [(0.4, 0.5, True), (0.9, 0.9, False)]
    assert len(prompt.positives) == 1 and len(prompt.negatives) == 1
    pixels = prompt.pixels(Image("x", width=200, height=100))
    assert (pixels.clicks[0].x, pixels.clicks[0].y) == (80, 50)


async def test_a_box_a_label_and_what_goes_wrong_are_answered_one_by_one(driver, platform) -> None:
    sam = Sam()
    boxed = call(platform, box=[0.1, 0.2, 0.5, 0.6], label="stop")
    nothing = call(platform)
    bad = call(platform, points=[{"x": 0.4, "y": 0.5, "positive": True}], label="bad")
    boom = call(platform, points=[{"x": 0.4, "y": 0.5, "positive": True}], label="boom")
    await serve_until_answered(driver, platform, sam, [boxed, nothing, bad, boom])
    answers = platform.annotation.answers
    assert answers[boxed] == {"points": [list(p) for p in SQUARE]} and sam.seen[0][3].box == (0.1, 0.2, 0.5, 0.6)
    assert sam.seen[0][3].label == "stop"
    assert answers[nothing] == {"error": "nothing pointed at"}
    assert "not valid" in answers[bad]["error"]
    assert "RuntimeError" in answers[boom]["error"]  # the person is told, the preannotator goes on


def test_only_a_preannotator_of_shapes_is_interactive() -> None:
    class Wrong(Preannotator):
        name = "ada/wrong"
        task_types = ("image_classification",)
        interactive = True

    with pytest.raises(ValueError, match="interactively"):
        Wrong().registration()
