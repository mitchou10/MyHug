"""What the examples that put a small dataset on the platform have in common: a dataset that is made or found again, a
task, and the answers of the source sent as the proposals of a run. Run one of them again and nothing is done twice.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/upload_qa.py

The proposals are never answers: a person keeps, corrects or rejects each one in the annotation space, and nothing is
counted or exported until then. A version holds 100 files at most, which is why each example sends a few items."""

import json
import urllib.parse
import urllib.request
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from myhug import Client
from myhug.datasets import Dataset
from myhug.errors import Conflict
from myhug.tasks import Task

HF_ROWS = "https://datasets-server.huggingface.co/rows"


def hf_rows(dataset: str, config: str, split: str, length: int) -> list[dict[str, Any]]:
    """The first rows of a public dataset of Hugging Face, by their API for the viewer (nothing to install)."""
    query = urllib.parse.urlencode(
        {"dataset": dataset, "config": config, "split": split, "offset": 0, "length": length}
    )
    with urllib.request.urlopen(f"{HF_ROWS}?{query}", timeout=60) as response:
        return json.load(response)["rows"]


def download(url: str, to: Path) -> Path:
    to.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, to)
    return to


def dataset_for(
    client: Client, name: str, *, modality: str, description: str, card: str, tags: Sequence[str]
) -> Dataset:
    """The dataset `name` (private), made, or found again with its description and card brought up to date."""
    try:
        dataset = client.datasets.create(
            name, modality=modality, description=description, tags=list(tags), visibility="private", card=card
        )
        print("created", dataset.address)
    except Conflict:  # a first run: go on with the same dataset
        mine = next(d for d in client.datasets.list(q=name) if d.name == name)
        dataset = client.datasets.get(f"{mine.owner}/{mine.name}").update(description=description, card=card)
        print("found", dataset.address)
    return dataset


def send(dataset: Dataset, folder: Path, message: str) -> Dataset:
    """Makes the dataset hold what the folder holds (a new version only if something changed), and waits until the
    platform has read it."""
    dataset.upload_folder(folder, delete=True, message=message, wait=True)
    return dataset.__class__(dataset._client, dataset._client.datasets.get(dataset.address).info)  # noqa: SLF001


def task_for(client: Client, dataset: Dataset, name: str, type: str, labels: Iterable[str] = (), **config: Any) -> Task:
    """The task `name` of the dataset, made when it is not there: `type`, one label for each name, and what the kind of
    task asks for (`text_column` for a text...)."""
    found = next((t for t in client.tasks.of(dataset.address) if t.info.name == name), None)
    if found:
        return found
    body = {"name": name, "type": type, "labels": [{"name": label} for label in labels], **config}
    made = client.tasks.get(client.json("POST", f"/api/datasets/{dataset.address}/tasks", json=body)["id"])
    print("made the task", made.id, f"({type}, {len(made.labels)} labels)")
    return made


def propose(task: Task, model: str, proposals: Sequence[dict[str, Any]]) -> None:
    """What `model` says of each row, as the proposals of one run: `{"split", "row_index", "payload"}`, or a `label`
    by its name. Done once: a run of that model that is already there is left as it is."""
    if any(run.info.model == model for run in task.runs()):
        print(f"the proposals of {model} are already there")
        return
    run = task.start_run(model, "1", expected=len(proposals))
    sent = run.send_proposals(proposals)
    run.finish()
    print(sent)
