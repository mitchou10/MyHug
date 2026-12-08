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
