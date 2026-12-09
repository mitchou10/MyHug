"""A trained model that proposes answers: the program that trained it serves it.

A trainer that writes `load(directory)` also registers as a preannotator under the same address. When a run is given
to it for a version of a model (the run's parameters say which, in `_model`), it downloads the files of that version,
calls `load` once and answers with what `load` gave."""

import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from myhug._preannotator import Item, PredictTask, Result, failing
from myhug._transfer import cache_folder
from myhug.preannotator import Preannotator

Predict = Callable[[PredictTask, list[Item]], Sequence[Result | dict[str, Any]]]
Fetch = Callable[[str, int], Path]


def folder_of(cache: Path | None, address: str, version: int) -> Path:
    owner, _, name = address.partition("/")
    return cache_folder(cache) / "models" / owner / name / str(version)


class Served(Preannotator):
    """The preannotator a trainer is when it can load the model it made. Made by `companion`."""

    def __init__(self, load: Callable[[Path], Predict], fetch: Fetch) -> None:
        self._load, self._fetch = load, fetch
        self._key: tuple[str, int] | None = None
        self._predict: Predict | None = None
        self._lock = threading.Lock()

    def predict(self, task: PredictTask, items: list[Item]) -> Sequence[Result | dict[str, Any]]:
        ref = task.params.get("_model")
        if not isinstance(ref, dict) or "name" not in ref or "version" not in ref:
            return failing(items, "This run does not say which version of which model to use")
        key = (str(ref["name"]), int(ref["version"]))
        with self._lock:
            if key != self._key:  # one version stays loaded: the next run for another one replaces it
                self._predict = self._load(self._fetch(*key))
                self._key = key
            predict = self._predict
        assert predict is not None
        return predict(task, items)


def companion(trainer: Any, fetch: Fetch) -> Served:
    """The preannotator of a trainer: its name, kinds of task, languages and sharing, serving what `load` gives."""
    kind = type(
        "Served",
        (Served,),
        {
            "name": trainer.name,
            "task_types": tuple(trainer.task_types),
            "version": trainer.version,
            "description": trainer.description,
            "modalities": tuple(trainer.modalities),
            "languages": tuple(trainer.languages),
            "shared": trainer.shared,
        },
    )
    return kind(trainer.load, fetch)
