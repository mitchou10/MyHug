import json
import logging

import pytest

from myhug import LLM, ClassMap, Detector, Grounding, Image, InvalidResult, Preannotator, Segmenter, ZeroShot

IMAGE = Image("https://x/a.png", width=200, height=100)


def fake_read(monkeypatch) -> None:
    monkeypatch.setattr(Image, "read", lambda self: b"bytes")


class Anything(Preannotator):
    name = "ada/any"
    task_types = ("image_classification", "image_detection", "image_segmentation", "image_polyline", "classification")
    task_types += ("ner", "qa", "cell_review")

    def __init__(self, adapter):
        self.adapter = adapter

    def predict(self, task, items):
        return self.adapter(task, items)


def run(adapter, type, labels, items, **config):
    p = Anything(adapter)
    task = p.task(type, labels)
    task.config.update(config)
    return p.dry_run(task, items)


def test_zero_shot_takes_the_most_likely_label_and_says_how_sure(monkeypatch) -> None:
    fake_read(monkeypatch)
    seen = []

    def score(image, prompts):
        seen.append(prompts)
        return [0.2, 0.7, 0.1]

    got = run(ZeroShot(score, template="a sign of {}"), "image_classification", ["stop", "yield", "go"], [IMAGE])
    assert seen == [["a sign of stop", "a sign of yield", "a sign of go"]]
    assert got[0].payload == {"label_id": "label:yield"} and got[0].confidence == 0.7


def test_zero_shot_for_several_labels_takes_those_above_the_threshold_and_at_least_one(monkeypatch) -> None:
    fake_read(monkeypatch)
    adapter = ZeroShot(lambda image, prompts: [0.6, 0.55, 0.1], threshold=0.5)
    got = run(adapter, "image_classification", ["red", "round", "big"], [IMAGE], multiple=True)
    assert got[0].payload == {"labels": ["label:red", "label:round"]}
    low = ZeroShot(lambda image, prompts: [0.2, 0.3, 0.1], threshold=0.5)
    assert run(low, "image_classification", ["red", "round", "big"], [IMAGE], multiple=True)[0].payload == {
        "labels": ["label:round"]
    }


def test_an_item_that_goes_wrong_fails_alone(monkeypatch) -> None:
    fake_read(monkeypatch)
    calls = []

    def score(image, prompts):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("out of memory")
        return [1.0, 0.0]

    got = run(ZeroShot(score), "image_classification", ["a", "b"], [IMAGE, IMAGE])
    assert got[0].error == "out of memory" and got[1].ok
    assert run(ZeroShot(lambda i, p: [1.0]), "image_classification", ["a", "b"], [IMAGE])[0].error == (
        "The model gave 1 scores for 2 prompts"
    )


def test_grounding_uses_the_labels_as_prompts_and_gives_boxes_by_fraction(monkeypatch) -> None:
    fake_read(monkeypatch)

    def detect(image, prompts):
        assert prompts == ["stop sign", "yield sign"]
        return [((20, 10, 100, 60), "stop sign", 0.9), ((0, 0, 10, 10), "yield sign", 0.1), ((0, 0, 1, 1), "cat", 0.9)]

    got = run(Grounding(detect, template="{} sign", threshold=0.3), "image_detection", ["stop", "yield"], [IMAGE])
    assert got[0].payload["objects"] == [
        {"label_id": "label:stop", "points": [[0.1, 0.1], [0.5, 0.1], [0.5, 0.6], [0.1, 0.6]]}
    ]  # the weak one and the prompt it was not given are left out
    assert got[0].confidence == 0.9


def test_a_detector_maps_its_classes_to_the_labels_and_says_what_it_leaves_out(monkeypatch, caplog) -> None:
    fake_read(monkeypatch)
    found = [
        ((0, 0, 100, 50), "person", 0.9),
        ((0, 0, 20, 20), "car", 0.8),
        ((0, 0, 9, 9), "bus", 0.9),
        ((1, 1, 5, 5), "cat", 0.9),
    ]
    classes = ClassMap("person=human, car=vehicle, bus=-")
    adapter = Detector(lambda image: found, classes)
    with caplog.at_level(logging.WARNING, logger="myhug.adapters"):
        got = run(adapter, "image_detection", ["human", "vehicle", "cat"], [IMAGE, IMAGE])
    assert [o["label_id"] for o in got[0].payload["objects"]] == ["label:human", "label:vehicle", "label:cat"]
    assert classes.left_out == {}  # bus is left out on purpose; cat has the name of a label
    unmapped = Detector(lambda image: found, "person=human")
    with caplog.at_level(logging.WARNING, logger="myhug.adapters"):
        run(unmapped, "image_detection", ["human"], [IMAGE, IMAGE])
    assert unmapped.classes.left_out == {"car": 2, "bus": 2, "cat": 2}
    assert [r.getMessage() for r in caplog.records].count(
        "the class 'car' of the model maps to no label of the task: it is left out"
    ) == 1


def test_a_class_mapped_to_a_label_that_does_not_exist_is_an_error_for_the_item(monkeypatch) -> None:
    fake_read(monkeypatch)
    adapter = Detector(lambda image: [((0, 0, 1, 1), "car", 0.9)], {"car": "truck"})
    assert "not a label of the task" in run(adapter, "image_detection", ["vehicle"], [IMAGE])[0].error


def test_the_classes_are_set_as_text_once() -> None:
    assert ClassMap.parse("person=human, car = vehicle ;bus=-\ntruck") == {
        "person": "human",
        "car": "vehicle",
        "bus": "-",
        "truck": "truck",
    }


def test_a_segmenter_gives_polygons_or_lines(monkeypatch) -> None:
    fake_read(monkeypatch)
    outline = [((20, 10), (100, 10), (100, 50)), "road", 0.8]
    adapter = Segmenter(lambda image: [tuple(outline)], "road=street")
    got = run(adapter, "image_segmentation", ["street"], [IMAGE])
    assert got[0].payload["objects"][0]["points"] == [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5]]
    line = Segmenter(lambda image: [(((0, 0), (200, 100)), "road", 0.5)], "road=street")
    assert run(line, "image_polyline", ["street"], [IMAGE])[0].payload["objects"][0]["points"] == [[0, 0], [1, 1]]


def test_boxes_may_already_be_fractions(monkeypatch) -> None:
    fake_read(monkeypatch)
    adapter = Detector(lambda image: [((0.1, 0.1, 0.5, 0.5), "a", 1.0)], pixels=False)
    assert run(adapter, "image_detection", ["a"], [Image("https://x/b.png")])[0].ok  # no size needed


def llm_of(reply):
    prompts = []

    def complete(prompt):
        prompts.append(prompt)
        return reply

    adapter = LLM(complete, instructions="Be brief.")
    adapter.prompts = prompts
    return adapter


def test_an_llm_classifies_with_the_labels_in_the_prompt_and_may_fence_its_json() -> None:
    adapter = llm_of('```json\n{"label": "pos"}\n```')
    got = run(adapter, "classification", ["pos", "neg"], ["great film"])
    assert got[0].payload == {"label_id": "label:pos"}
    assert adapter.prompts[0].startswith("Be brief.") and "- pos\n- neg" in adapter.prompts[0]
    assert "great film" in adapter.prompts[0]
    assert "not a label" in run(llm_of('{"label": "meh"}'), "classification", ["pos", "neg"], ["x"])[0].error
    assert "JSON" in run(llm_of("I think it is positive"), "classification", ["pos"], ["x"])[0].error


def test_an_llm_finds_entities_and_the_adapter_counts_the_characters() -> None:
    reply = json.dumps(
        {
            "entities": [
                {"text": "ada", "label": "person"},
                {"text": "nobody", "label": "person"},
                {"text": "2024", "label": "year"},
                {"text": "x", "label": "alien"},
            ]
        }
    )
    text = "ada met ada in 2024"
    got = run(llm_of(reply), "ner", ["person", "year"], [text])[0].payload["spans"]
    assert [(s["start"], s["end"], s["label_id"]) for s in got] == [
        (0, 3, "label:person"),
        (8, 11, "label:person"),
        (15, 19, "label:year"),
    ]  # a passage that is not in the text, or with a label the task lacks, is left out


def test_an_llm_answers_questions_with_the_passage_when_there_is_one() -> None:
    reply = json.dumps({"pairs": [{"question": "Who?", "answer": "ada"}, {"question": "Why?", "answer": "for fun"}]})
    got = run(llm_of(reply), "qa", [], ["ada came"])[0].payload["pairs"]
    assert got[0]["answer_span"] == {"start": 0, "end": 3} and "answer_span" not in got[1]


def test_an_llm_reviews_the_cells_of_a_row() -> None:
    reply = json.dumps({"cells": [{"column": "qty", "issue": "outlier", "corrected_value": 5}]})
    got = run(llm_of(reply), "cell_review", ["outlier"], [{"price": 5, "qty": 500}])
    assert got[0].payload["cells"] == [{"column": "qty", "issue_label_id": "label:outlier", "corrected_value": "5"}]
    with pytest.raises(InvalidResult, match="no column"):
        run(
            llm_of(json.dumps({"cells": [{"column": "nope", "issue": "outlier"}]})),
            "cell_review",
            ["outlier"],
            [{"a": 1}],
        )


def test_an_llm_adapter_does_not_answer_a_task_it_has_no_prompt_for() -> None:
    with pytest.raises(ValueError, match="does not answer image_detection"):
        run(llm_of("{}"), "image_detection", ["a"], [IMAGE])
