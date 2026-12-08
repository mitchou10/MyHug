"""Puts a dataset of texts to classify on the platform: 12 reviews of Rotten Tomatoes, `neg` or `pos`.

Each row is a review; the task is `classification`. The labels of the source come as the proposals of a run called
`rotten-tomatoes/ground-truth`: a person keeps, corrects or rejects each one in the annotation space.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/upload_text_classification.py [name]

Rotten Tomatoes: Pang and Lee, 2005. The dataset is made private."""

import json
import sys
import tempfile
from pathlib import Path

from _common import dataset_for, hf_rows, propose, send, task_for

from myhug import Client

ITEMS = 12
LABELS = ("neg", "pos")
CARD = """# Rotten Tomatoes (a sample)

12 movie reviews, `neg` or `pos`: `train.jsonl`, one review by line (`text`, `label`). Pang and Lee, 2005."""


def main(name: str = "rotten-tomatoes-sample") -> None:
    rows = [r["row"] for r in hf_rows("cornell-movie-review-data/rotten_tomatoes", "default", "train", ITEMS)]
    with Client() as client, tempfile.TemporaryDirectory() as work:  # MYHUG_URL and MYHUG_TOKEN
        folder = Path(work)
        (folder / "train.jsonl").write_text(
            "\n".join(json.dumps({"text": r["text"], "label": LABELS[r["label"]]}) for r in rows) + "\n"
        )

        dataset = dataset_for(
            client, name, modality="text", description="12 movie reviews, negative or positive",
            card=CARD, tags=["classification", "sentiment"],
        )  # fmt: skip
        send(dataset, folder, "Rotten Tomatoes sample")
        task = task_for(client, dataset, "sentiment", "classification", LABELS, text_column="text")

        propose(task, "rotten-tomatoes/ground-truth", [
            {"split": "train", "row_index": i, "label": LABELS[r["label"]]} for i, r in enumerate(rows)
        ])  # fmt: skip
        print("ready:", dataset.address)


if __name__ == "__main__":
    main(*sys.argv[1:2])
