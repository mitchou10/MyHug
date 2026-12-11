"""The examples of `examples/` run: what they give is what the platform takes."""

import importlib.util
from pathlib import Path
from types import ModuleType

EXAMPLES = Path(__file__).parent.parent / "examples"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"examples_{name}", EXAMPLES / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_text_classifier() -> None:
    mood = load("classify_text").Mood()
    got = mood.dry_run(mood.task("classification", ["pos", "neg"]), ["A great film!", "dull", " "])
    assert [r.payload.get("label_id") for r in got] == ["label:pos", "label:neg", None]
    assert got[2].error == "The text is empty" and got[0].confidence > got[1].confidence


def test_the_entities() -> None:
    finder = load("find_entities").Entities()
    task = finder.task("ner", ["year", "email"])
    text = "Mail ada@example.com in 2024"
    spans = finder.dry_run(task, [text])[0].payload["spans"]
    assert {(text[s["start"] : s["end"]]) for s in spans} == {"ada@example.com", "2024"}
    assert len(finder.dry_run(finder.task("ner", ["year"]), [text])[0].payload["spans"]) == 1  # a label the task lacks


def test_the_cells() -> None:
    outliers = load("review_cells").Outliers()
    task = outliers.task("cell_review", ["outlier"], limit=100)
    got = outliers.dry_run(task, [{"price": 5, "qty": 500}])[0].payload["cells"]
    assert [c["column"] for c in got] == ["qty"]


def test_the_images() -> None:
    from myhug import Image

    shapes = load("describe_images").Shapes()
    task = shapes.task("image_caption")
    wide, tall = Image("https://x/a.png", width=40, height=10), Image("https://x/b.png", width=10, height=40)
    got = shapes.dry_run(task, [wide, tall, Image("https://x/c.png")])
    assert got[0].payload == {"captions": ["A wide image of 40 by 10 pixels"]}
    assert got[1].payload["captions"] == ["A tall image of 10 by 40 pixels"] and got[2].error == "The image has no size"
    kinds = shapes.task("image_classification", ["wide", "tall"])
    assert shapes.dry_run(kinds, [wide])[0].payload["label_id"] == "label:wide"
    several = shapes.task("image_classification", ["wide", "tall"])
    several.config["multiple"] = True
    assert shapes.dry_run(several, [tall])[0].payload["labels"] == ["label:tall"]


def test_the_ratings() -> None:
    from myhug import Image, Item
    from myhug._preannotator import check

    pixels = load("rate_images").Pixels()
    task = pixels.task("image_rating")
    task.config.update({"min": 1, "max": 5, "step": 1})
    big, small = Image("https://x/a.png", width=2000, height=1000), Image("https://x/b.png", width=100, height=100)
    got = pixels.dry_run(task, [big, small, Image("https://x/c.png")])
    assert [g.payload.get("value") for g in got] == [5, 1, None] and got[2].error == "The image has no size"
    assert check(task, Item("r"), task.value(6)) == "The number lies within the scale: 1 to 5"


def test_the_shapes() -> None:
    from myhug import Image

    outliner = load("outline_images").Outliner()
    image = Image("https://x/a.png", width=100, height=50)
    boxes = outliner.dry_run(outliner.task("image_detection", ["sign"]), [image])[0].payload["objects"]
    assert boxes[0]["points"] == [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]
    assert outliner.dry_run(outliner.task("image_segmentation", ["sign"]), [image])[0].ok
    assert outliner.dry_run(outliner.task("image_polyline", ["road"]), [image])[0].ok
    assert outliner.dry_run(outliner.task("image_keypoints", ["head"]), [image])[0].payload["keypoints"][0]["x"] == 0.5
    assert outliner.dry_run(outliner.task("image_detection"), [image])[0].error == "The task has no label"


def test_the_adapters_of_each_family(monkeypatch) -> None:
    from myhug import Image

    monkeypatch.setattr(Image, "read", lambda self: b"bytes")
    mod = load("model_adapters")
    image = Image("https://x/a.png", width=200, height=100)
    clip = mod.Clip()
    clip.setup()
    assert (
        clip.dry_run(clip.task("image_classification", ["stop", "go"]), [image])[0].payload["label_id"] == "label:stop"
    )
    dino = mod.Dino()
    dino.setup()
    assert (
        dino.dry_run(dino.task("image_detection", ["stop"]), [image])[0].payload["objects"][0]["label_id"]
        == "label:stop"
    )
    yolo = mod.Yolo()
    boxes = yolo.dry_run(yolo.task("image_detection", ["human", "vehicle"]), [image])[0].payload["objects"]
    assert [o["label_id"] for o in boxes] == ["label:human", "label:vehicle"]  # bus is left out, as the parameter says
    mood = mod.Mood()
    mood.setup()
    assert mood.dry_run(mood.task("classification", ["pos", "neg"]), ["fine"])[0].payload["label_id"] == "label:pos"


def test_the_sounds_and_the_videos() -> None:
    from myhug import Media

    marker = load("mark_sounds").Marker()
    sound = Media("https://x/a.wav", "a.wav", duration_s=4.0)
    segments = marker.task("audio_segments", ["bird"])
    assert marker.dry_run(segments, [sound])[0].payload["regions"] == [
        {"start": 0, "end": 2.0, "track": 0, "label_ids": ["label:bird"]}
    ]
    text = marker.dry_run(marker.task("audio_transcription"), [sound])[0].payload["regions"][0]
    assert text["text"] == "..." and text["label_ids"] == []
    assert marker.dry_run(marker.task("video_caption"), [sound])[0].payload["captions"] == ["A file of 4.0 seconds"]
    assert marker.dry_run(marker.task("video_classification", ["clip"]), [sound])[0].payload["label_id"] == "label:clip"
    assert marker.dry_run(segments, [Media("https://x/b.wav", duration_s=0.04)])[0].error == "The file is too short"
    assert marker.dry_run(marker.task("audio_segments"), [sound])[0].error == "The task has no label"


def test_a_stretch_is_checked_against_the_file() -> None:
    import pytest

    from myhug import InvalidResult, Media, Preannotator

    def ears(make):
        class Ears(Preannotator):
            name = "ada/ears"
            task_types = ("audio_segments", "audio_transcription")

            def predict(self, task, items):
                return [make(task) for _ in items]

        return Ears()

    sound = Media("https://x/a.wav", duration_s=2.5)
    for make, kind, why in (
        (lambda t: t.segments([(0, 9, "bird")]), "audio_segments", "ends after the file"),
        (lambda t: t.segments([(1, 1.01, "bird")]), "audio_segments", "0.05 s"),
        (lambda t: t.transcript([(0, 1, "")]), "audio_transcription", "text or a label"),
    ):
        model = ears(make)
        with pytest.raises(InvalidResult, match=why):
            model.dry_run(model.task(kind, ["bird"]), [sound])


def test_the_click_outliner() -> None:
    from myhug import Click, Image, Prompt
    from myhug._preannotator import answer_of

    mod = load("outline_from_click").ClickOutliner()
    task = mod.task("image_segmentation", ["sign"])
    image = Image("https://x/a.png", width=200, height=100)
    got = mod.outline(task, image, Prompt((Click(0.5, 0.5),)))
    assert answer_of(got) == {"points": [[0.4, 0.4], [0.6, 0.4], [0.6, 0.6], [0.4, 0.6]]}
    assert answer_of(mod.outline(task, image, Prompt(box=(0.1, 0.1, 0.5, 0.5))))["points"][0] == [0.1, 0.1]
    assert answer_of(mod.outline(task, image, Prompt()))["error"] == "Click on the object"


def test_the_tracking() -> None:
    import pytest

    from myhug import InvalidResult, Media, Preannotator

    marker = load("mark_sounds").Marker()
    clip = Media("https://x/a.mp4", "a.mp4", duration_s=4.0)
    got = marker.dry_run(marker.task("video_tracking", ["car"]), [clip])[0].payload["tracks"]
    assert got[0]["keyframes"][1] == {"t": 2.0, "box": [0.5, 0.5, 0.9, 0.9], "outside": False}

    def tracker(make):
        class Tracker(Preannotator):
            name = "ada/tracker"
            task_types = ("video_tracking",)

            def predict(self, task, items):
                return [make(task) for _ in items]

        return Tracker()

    for make, why in (
        (lambda t: t.tracks([("car", [(9, (0.1, 0.1, 0.4, 0.4))])]), "after the end"),
        (lambda t: t.tracks([("car", [(0, (0.5, 0.5, 0.2, 0.2))])]), "first corner before"),
        (
            lambda t: t.tracks([("car", [(0, (0.1, 0.1, 0.4, 0.4)), (0, (0.2, 0.2, 0.5, 0.5))])]),
            "one keyframe at a time",
        ),
        (lambda t: t.tracks([("car", [(0, (0.1, 0.1, 0.4, 0.4), True)])]), "where the object is seen"),
    ):
        model = tracker(make)
        with pytest.raises(InvalidResult, match=why):
            model.dry_run(model.task("video_tracking", ["car"]), [clip])


def test_the_series() -> None:
    import pytest

    from myhug import InvalidResult, Preannotator, Series

    marker = load("mark_series").SeriesMarker()
    series = Series("https://x/a.csv", "store-01/a.csv", key="store-01/a", points=10)
    assert marker.dry_run(marker.task("timeseries_segments", ["odd"]), [series])[0].payload["regions"][0] == {
        "start": 5,
        "end": 9,
        "track": 0,
        "label_ids": ["label:odd"],
    }
    assert marker.dry_run(marker.task("timeseries_caption"), [series])[0].payload["captions"] == [
        "A series of 10 points"
    ]
    assert (
        marker.dry_run(marker.task("timeseries_classification", ["odd"]), [series])[0].payload["label_id"]
        == "label:odd"
    )
    assert marker.dry_run(marker.task("timeseries_segments", ["odd"]), [Series("https://x/b.csv", points=2)])[0].error

    class Late(Preannotator):
        name = "ada/late"
        task_types = ("timeseries_segments",)

        def predict(self, task, items):
            return [task.segments([(0, 12, "odd")]) for _ in items]

    late = Late()
    with pytest.raises(InvalidResult, match="after the series"):
        late.dry_run(late.task("timeseries_segments", ["odd"]), [series])
    short = Late()
    short.predict = lambda task, items: [task.segments([(1, 1.5, "odd")]) for _ in items]  # type: ignore[method-assign]
    with pytest.raises(InvalidResult, match="1 point"):
        short.dry_run(short.task("timeseries_segments", ["odd"]), [series])


def test_the_pairs() -> None:
    judge = load("judge_pairs").Judge()
    task = judge.task("preference", ["A", "B", "tie"])
    task.config = {"output_columns": ["short", "long"]}
    rows = [{"short": "a", "long": "a much longer answer"}, {"short": "same", "long": "same"}]
    got = judge.dry_run(task, rows)
    assert [r.payload["label_id"] for r in got] == ["label:B", "label:tie"]


def test_the_rewriter() -> None:
    import pytest

    from myhug import InvalidResult

    shout = load("rewrite_text").Shout()
    task = shout.task("text_to_text")
    task.config = {"max_answers": 1}
    got = shout.dry_run(task, ["hello", " "])
    assert got[0].payload == {"captions": ["HELLO"]} and got[1].error == "The text is empty"
    shout.predict = lambda task, items: [task.write(["a", "b"]) for _ in items]  # type: ignore[method-assign]
    with pytest.raises(InvalidResult, match="1 to 1 texts"):
        shout.dry_run(task, ["hello"])
