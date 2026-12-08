"""Puts a dataset of texts to mark on the platform: 6 short sentences with the people, places and organizations in them.

Each row is a sentence; the task is `ner` (passages of the text marked with a label). The passages come as the proposals
of a run called `example/entities`: the annotation space shows them marked in the text, and a person keeps, corrects or
rejects each one. The sentences are written for the example, so there is nothing to download.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/upload_entities.py [name]"""

import json
import sys
import tempfile
from pathlib import Path

from _common import dataset_for, propose, send, task_for

from myhug import Client

LABELS = ("PER", "ORG", "LOC")
# (sentence, ["the words LABEL"]): the offsets are found in the sentence.
SENTENCES = [
    (
        "Marie Curie worked in Paris at the University of Paris.",
        ["Marie Curie PER", "Paris LOC", "University of Paris ORG"],
    ),
    (
        "Satya Nadella leads Microsoft from its campus in Redmond.",
        ["Satya Nadella PER", "Microsoft ORG", "Redmond LOC"],
    ),
    ("The European Space Agency launched a probe from Kourou.", ["European Space Agency ORG", "Kourou LOC"]),
    ("Ada Lovelace wrote about the Analytical Engine in London.", ["Ada Lovelace PER", "London LOC"]),
    ("Toyota opened a new factory near Nagoya last year.", ["Toyota ORG", "Nagoya LOC"]),
    (
        "Greta Thunberg spoke to the United Nations in New York.",
        ["Greta Thunberg PER", "United Nations ORG", "New York LOC"],
    ),
]
CARD = "# Sentences with entities\n\n6 short sentences written for the example: `train.jsonl`, one by line (`text`)."


def main(name: str = "entities-sample") -> None:
    with Client() as client, tempfile.TemporaryDirectory() as work:  # MYHUG_URL and MYHUG_TOKEN
        folder = Path(work)
        (folder / "train.jsonl").write_text("\n".join(json.dumps({"text": text}) for text, _ in SENTENCES) + "\n")

        dataset = dataset_for(
            client, name, modality="text", description="6 sentences with people, places and organizations",
            card=CARD, tags=["ner"],
        )  # fmt: skip
        send(dataset, folder, "Sentences")
        task = task_for(client, dataset, "entities", "ner", LABELS, text_column="text")

        def spans(text: str, found: list[str]) -> list[dict]:
            out = []
            for one in found:
                words, label = one.rsplit(" ", 1)
                start = text.index(words)
                out.append({"start": start, "end": start + len(words), "label_id": task.labels[label]})
            return out

        propose(task, "example/entities", [
            {"split": "train", "row_index": i, "payload": {"spans": spans(text, found)}}
            for i, (text, found) in enumerate(SENTENCES)
        ])  # fmt: skip
        print("ready:", dataset.address)


if __name__ == "__main__":
    main(*sys.argv[1:2])
