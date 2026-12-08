"""Shows the boxes of `annotations.json` (see upload_detection_dataset.py) on the images of the dataset.

It makes a task of *detection* on the dataset (one label for each kind of object that is there) and sends the boxes as
the proposals of a run called `coco/ground-truth`. Open the task in the annotation space: each image shows its boxes,
and a person keeps, corrects or rejects them. They are proposals, never answers: nothing is counted or exported until a
person decides.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/show_boxes_on_dataset.py [owner/name]

Only the people who can edit the dataset can do it. Run again: the task is found, and the proposals replace the ones of
the run that were sent before."""

import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from myhug import Client

TASK = "boxes"
MODEL = "coco/ground-truth"


def label_of(name: str) -> str:
    return name.replace("_", " ")


def corners(box: list[float]) -> list[list[float]]:
    """A box of the file (x centre, y centre, width, height) as the 4 corners the platform keeps."""
    x, y, w, h = box
    x1, y1, x2, y2 = (max(0.0, x - w / 2), max(0.0, y - h / 2), min(1.0, x + w / 2), min(1.0, y + h / 2))
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def main(address: str = "") -> None:
    with Client() as client, tempfile.TemporaryDirectory() as work:  # MYHUG_URL and MYHUG_TOKEN
        if not address:
            found = next(d for d in client.datasets.list(q="coco128-detection") if d.name == "coco128-detection")
            address = f"{found.owner}/{found.name}"
        dataset = client.datasets.get(address)
        (file,) = dataset.download(work, path="annotations.json")
        described = json.loads(Path(file).read_text())

        # The rows of a task on images: the images of a split in the order of their path.
        by_split: dict[str, list[dict]] = defaultdict(list)
        for image in described["images"]:
            by_split[image["file"].split("/")[0]].append(image)

        used = sorted({label_of(o["name"]) for image in described["images"] for o in image["objects"]})
        task = next((t for t in client.tasks.of(address) if t.info.name == TASK), None)
        if task is None:
            body = {"name": TASK, "type": "image_detection", "labels": [{"name": name} for name in used]}
            task = client.tasks.get(client.json("POST", f"/api/datasets/{address}/tasks", json=body)["id"])
            print("made the task", task.id, "with", len(used), "labels")
        else:
            print("found the task", task.id)

        proposals = [
            {
                "split": split,
                "row_index": row,
                "payload": {
                    "objects": [
                        {"label_id": task.labels[label_of(o["name"])], "points": corners(o["box"])}
                        for o in image["objects"]
                    ]
                },
            }
            for split, images in by_split.items()
            for row, image in enumerate(sorted(images, key=lambda i: i["file"]))
        ]
        run = task.start_run(MODEL, "1", expected=len(proposals))
        sent = run.send_proposals(proposals)
        run.finish()
        print(sent)
        print(f"open it: {client.url}/datasets/{address}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
