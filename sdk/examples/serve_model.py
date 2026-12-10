"""Serves a model: a program that answers the calls to a model of the platform. Nothing to install, and it needs no open
port: it asks the platform for the calls.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/serve_model.py

Try it without a server first: `python examples/serve_model.py --try`.

The model `ada/mood` must exist, with a version whose contract says what a call carries (see `Model.publish`):
input `{"text": "text"}`, output the labels `pos` and `neg`."""

import json
import sys
from pathlib import Path

from myhug import ModelRuntime, serve_model

CONTRACT = {"input": [{"name": "text", "kind": "text"}], "output": {"labels": ["pos", "neg"]}}


class Mood(ModelRuntime):
    name = "ada/mood"  # the model: `owner/name`
    versions = ("latest",)  # numbers of the model, or `latest`
    max_calls = 4  # the most calls it takes at once

    def __init__(self) -> None:
        self.words: dict[int, set[str]] = {}

    def load(self, version: int, directory: Path) -> None:
        """Called once for each version, with its files downloaded: here a list of the words that are positive."""
        self.words[version] = set(json.loads((directory / "words.json").read_text()))

    def predict(self, version: int, inputs: dict, params: dict) -> str:
        return "pos" if self.words[version] & set(inputs["text"].lower().split()) else "neg"


if __name__ == "__main__":
    if "--try" in sys.argv:
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "words.json").write_text(json.dumps(["good", "great"]))
            print(Mood().dry_run(1, "a great film", contract=CONTRACT, directory=folder))
    else:
        serve_model(Mood())  # `await aserve_model(Mood())` with asyncio
