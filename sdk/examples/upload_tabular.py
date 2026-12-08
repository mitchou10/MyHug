"""Puts a table on the platform: 30 penguins (species, island, measures), and a task that gives each row a species.

The task is `row_label` (one label for a whole row of the table). The species of the source come as the proposals of a
run called `penguins/ground-truth`: a person keeps, corrects or rejects each one in the annotation space.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/upload_tabular.py [name]

The penguins: Gorman, Williams and Fraser, 2014 (palmerpenguins, CC0), as published by seaborn-data. Private dataset."""

import csv
import sys
import tempfile
from pathlib import Path

from _common import dataset_for, download, propose, send, task_for

from myhug import Client

SOURCE = "https://raw.githubusercontent.com/mwaskom/seaborn-data/master/penguins.csv"
ITEMS = 30
SPECIES = ("Adelie", "Chinstrap", "Gentoo")
CARD = (
    "# Penguins (a sample)\n\n30 penguins of the Palmer Archipelago: `train.csv` (species, island, measures, sex). CC0."
)


def main(name: str = "penguins-sample") -> None:
    with Client() as client, tempfile.TemporaryDirectory() as work:  # MYHUG_URL and MYHUG_TOKEN
        folder = Path(work) / "data"
        source = download(SOURCE, Path(work) / "penguins.csv")
        with source.open(newline="") as f:
            rows = [r for r in csv.DictReader(f) if all(r.values())]  # the rows with something missing are left out
        # Some of each species: every 5th row of the table, which is in the order of the species.
        rows = rows[:: max(1, len(rows) // ITEMS)][:ITEMS]
        folder.mkdir()
        with (folder / "train.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

        dataset = dataset_for(
            client, name, modality="tabular", description="30 penguins with their measures",
            card=CARD, tags=["tabular", "penguins"],
        )  # fmt: skip
        send(dataset, folder, "Penguins sample")
        task = task_for(client, dataset, "species", "row_label", SPECIES)

        propose(task, "penguins/ground-truth", [
            {"split": "train", "row_index": i, "label": r["species"]} for i, r in enumerate(rows)
        ])  # fmt: skip
        print("ready:", dataset.address)


if __name__ == "__main__":
    main(*sys.argv[1:2])
