import asyncio
from pathlib import Path

import pytest

from myhug import Failed, Image, InvalidResult, Item, Preannotator
from tests.test_preannotator import serve_it

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 8
IMAGES = [
    {"path": "train/a.png", "width": 640, "height": 480},
    {"path": "train/b.png", "width": 100, "height": 300},
    {"path": "train/c.png"},  # a file the platform could not read
]


class Shapes(Preannotator):
    name = "ada/shapes"
    task_types = ("image_classification", "image_caption", "image_vqa")
    modalities = ("image",)

    def predict(self, task, items):
        out = []
        for item in items:
            if item.image.width is None:
                out.append(Failed("no size"))
            elif task.type == "image_caption":
                out.append(task.describe([f"{item.image.width} by {item.image.height}"]))
            elif task.type == "image_vqa":
                out.append(task.answers([{"question": "Wide?", "answer": "yes" if item.image.width > 400 else "no"}]))
            elif task.config.get("multiple"):
                out.append(task.multilabel(["wide", "tall"] if item.image.width > 400 else ["tall"]))
            else:
                out.append(task.label("wide" if item.image.width > item.image.height else "tall"))
        return out


def images_of(platform, **task):
    made = platform.annotation.add_task(
        type=task.pop("type", "image_classification"), labels=("wide", "tall"), config=task or {}
    )
    platform.annotation.give_images(made, IMAGES)
    return made


async def test_a_task_on_images_gives_the_image_of_each_item_and_what_it_says_is_sent(driver, platform) -> None:
    task = images_of(platform)
    seen = []

    class Spy(Shapes):
        def predict(self, task, items):
            seen.extend((i.ref, i.text, i.image.path, i.image.url.split("?")[0]) for i in items)
            return super().predict(task, items)

    served = await serve_it(driver, Spy(), max_batches=1)
    assert seen[0] == ("train:0", None, "train/a.png", "https://files.example.com/train/a.png")
    assert (served.proposals, served.failures) == (2, 1)
    sent = platform.annotation.results[0]
    wide, tall = (next(x["id"] for x in task["labels"] if x["name"] == n) for n in ("wide", "tall"))
    assert [(p["row_index"], p["payload"]) for p in sent["proposals"]] == [
        (0, {"label_id": wide}),
        (1, {"label_id": tall}),
    ]
    assert sent["failures"] == [{"split": "train", "row_index": 2, "message": "no size"}]


async def test_several_labels_descriptions_and_questions_are_what_the_task_asks(driver, platform) -> None:
    images_of(platform, multiple=True)
    await serve_it(driver, Shapes(), max_batches=1)
    first = platform.annotation.results[0]["proposals"][0]["payload"]
    assert len(first["labels"]) == 2 and "label_id" not in first


@pytest.mark.parametrize(("type", "key"), [("image_caption", "captions"), ("image_vqa", "pairs")])
async def test_captions_and_answers_to_questions_about_an_image(driver, platform, type, key) -> None:
    images_of(platform, type=type)
    await serve_it(driver, Shapes(), max_batches=1)
    assert list(platform.annotation.results[0]["proposals"][0]["payload"]) == [key]


def test_a_trial_with_files_checks_what_the_platform_would_check(tmp_path: Path) -> None:
    file = tmp_path / "x.png"
    file.write_bytes(PNG)

    class Reads(Preannotator):
        name = "ada/reads"
        task_types = ("image_caption",)

        def predict(self, task, items):
            return [task.describe([f"{len(i.image.read())} bytes"]) for i in items]

    reads = Reads()
    got = reads.dry_run(reads.task("image_caption"), [file, Image.of_file(file)])
    assert [r.payload for r in got] == [{"captions": ["16 bytes"]}] * 2
    shapes = Shapes()
    task = shapes.task("image_classification", ["wide", "tall"])
    item = Item.sample(Image("https://x/y.png", width=10, height=20))
    assert shapes.dry_run(task, [item])[0].payload["label_id"] == "label:tall"


@pytest.mark.parametrize(
    ("type", "config", "payload", "why"),
    [
        ("image_classification", {}, {"labels": ["label:a"]}, "A label of the task"),
        ("image_classification", {"multiple": True}, {"label_id": "label:a"}, "several labels"),
        ("image_classification", {"multiple": True}, {"labels": []}, "several labels"),
        ("image_caption", {}, {"captions": []}, "descriptions"),
        ("image_caption", {}, {"captions": ["ok", " "]}, "says something"),
        ("image_vqa", {}, {"pairs": [{"question": "q", "answer_span": {"start": 0, "end": 1}}]}, "no passages"),
        ("image_vqa", {}, {"pairs": []}, "Questions"),
    ],
)
def test_what_the_platform_would_refuse_is_told_before_sending(type, config, payload, why) -> None:
    class Wrong(Preannotator):
        name = "ada/wrong"
        task_types = (type,)

        def predict(self, task, items):
            return [payload for _ in items]

    wrong = Wrong()
    task = wrong.task(type, ["a"])
    task.config.update(config)
    with pytest.raises(InvalidResult, match=why):
        wrong.dry_run(task, [Image("https://x/y.png")])


async def test_an_image_is_read_only_from_an_http_address_and_a_file_only_when_it_is_yours(tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("no")
    with pytest.raises(ValueError, match="http"):
        Image(secret.as_uri()).read()  # an address given by a server is never a file of this machine
    assert Image.of_file(secret).read() == b"no"
    assert await asyncio.wait_for(Image.of_file(secret).aread(), 5) == b"no"
