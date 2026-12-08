"""Puts a dataset of object detection on the platform, with its boxes drawn on the images: COCO128 (99 photos, 80 kinds
of objects). One command does all of it:

1. downloads and unzips COCO128 (the photos and one text file of boxes for each);
2. makes the dataset and sends the photos, in a folder per split (each file in `train/` or `validation/` is a row), with
   `annotations.json`: for each photo its objects, with the number and the name of the class and the box (x centre,
   y centre, width and height, as fractions of the image);
3. makes a task of *detection* on it, with a label for each kind of object that is there;
4. sends the boxes as the proposals of a run called `coco/ground-truth`: the annotation space draws them on the images,
   and a person keeps, corrects or rejects each one. They are proposals, never answers: nothing is counted or exported
   until a person decides.

A version holds 100 files at most (the server's DATASET_VERSION_MAX_FILES): hence 99 photos and one file of boxes, not
one file per photo. Run it again and nothing is done twice.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/upload_detection_dataset.py [name]

The photos come from COCO (CC BY 4.0 for the annotations, the photos keep the licenses of Flickr), packaged by
Ultralytics (https://github.com/ultralytics/yolov5, GPL-3.0). The dataset is made private: look at the licenses before
you make it public."""

import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

from myhug import Client
from myhug.datasets import Dataset
from myhug.errors import Conflict

SOURCE = "https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip"
PHOTOS = 99  # one file of boxes makes the 100 of a version
VALIDATION = 19  # the last photos, the others are `train`

CLASSES = (
    "person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant stop_sign "
    "parking_meter bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella "
    "handbag tie suitcase frisbee skis snowboard sports_ball kite baseball_bat baseball_glove skateboard "
    "surfboard tennis_racket bottle wine_glass cup fork knife spoon bowl banana apple sandwich orange "
    "broccoli carrot hot_dog pizza donut cake chair couch potted_plant bed dining_table toilet tv laptop "
    "mouse remote keyboard cell_phone microwave oven toaster sink refrigerator book clock vase scissors "
    "teddy_bear hair_drier toothbrush"
).split()

CARD = """# COCO128 (detection)

99 photos of the COCO dataset with their boxes: 80 in `train`, 19 in `validation`.

- `train/`, `validation/`: the photos (one row each).
- `annotations.json`: for each photo, its objects: `class` (the number), `name`, and `box` = `[x_center, y_center,
  width, height]` as fractions of the image. `classes` gives the name of each class number.

Annotations: COCO Consortium, CC BY 4.0. The photos keep the licenses of Flickr. Packaged by Ultralytics (coco128).
"""


TASK = "boxes"
MODEL = "coco/ground-truth"
DESCRIPTION = "COCO128: 99 photos with the boxes of 80 kinds of objects"


def fetch(into: Path) -> Path:
    archive = into / "coco128.zip"
    urllib.request.urlretrieve(SOURCE, archive)
    with zipfile.ZipFile(archive) as z:
        z.extractall(into)
    return into / "coco128"


def lay_out(source: Path, target: Path) -> None:
    photos = sorted((source / "images" / "train2017").glob("*.jpg"))[:PHOTOS]
    described = []
    for i, photo in enumerate(photos):
        split = "validation" if i >= len(photos) - VALIDATION else "train"
        (target / split).mkdir(parents=True, exist_ok=True)
        shutil.copy(photo, target / split / photo.name)
        objects = []
        boxes = source / "labels" / "train2017" / f"{photo.stem}.txt"
        for line in boxes.read_text().splitlines() if boxes.exists() else []:
            number, *box = line.split()
            objects.append({"class": int(number), "name": CLASSES[int(number)], "box": [float(x) for x in box]})
        described.append({"file": f"{split}/{photo.name}", "objects": objects})
    (target / "annotations.json").write_text(json.dumps({"classes": CLASSES, "images": described}, indent=1))


def label_of(name: str) -> str:
    return name.replace("_", " ")


def corners(box: list[float]) -> list[list[float]]:
    """A box of the file (x centre, y centre, width, height) as the 4 corners the platform keeps."""
    x, y, w, h = box
    x1, y1, x2, y2 = (max(0.0, x - w / 2), max(0.0, y - h / 2), min(1.0, x + w / 2), min(1.0, y + h / 2))
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def show_boxes(client: Client, dataset: Dataset, folder: Path) -> None:
    """A task of detection on the dataset, and the boxes of `annotations.json` as the proposals of one run."""
    described = json.loads((folder / "annotations.json").read_text())
    used = sorted({label_of(o["name"]) for image in described["images"] for o in image["objects"]})
    task = next((t for t in client.tasks.of(dataset.address) if t.info.name == TASK), None)
    if task is None:
        body = {"name": TASK, "type": "image_detection", "labels": [{"name": name} for name in used]}
        task = client.tasks.get(client.json("POST", f"/api/datasets/{dataset.address}/tasks", json=body)["id"])
        print("made the task", task.id, "with", len(used), "labels")
    if any(run.info.model == MODEL for run in task.runs()):
        print("the boxes are already there")
        return

    # The rows of a task on images: the images of a split in the order of their path.
    by_split: dict[str, list[dict]] = defaultdict(list)
    for image in described["images"]:
        by_split[image["file"].split("/")[0]].append(image)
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


def main(name: str = "coco128-detection") -> None:
    with Client() as client, tempfile.TemporaryDirectory() as work:  # MYHUG_URL and MYHUG_TOKEN
        work_dir = Path(work)
        print("downloading COCO128...")
        source = fetch(work_dir)
        folder = work_dir / "dataset"
        lay_out(source, folder)

        try:
            dataset = client.datasets.create(
                name,
                modality="image",
                description=DESCRIPTION,
                tags=["detection", "coco"],
                visibility="private",
                card=CARD,
            )
            print("created", dataset.address)
        except Conflict:  # a first run that did not finish: go on with the same dataset
            mine = next(d for d in client.datasets.list(q=name) if d.name == name)
            dataset = client.datasets.get(f"{mine.owner}/{mine.name}").update(description=DESCRIPTION, card=CARD)
            print("found", dataset.address)

        dataset.upload_folder(folder, delete=True, message="COCO128", wait=True)  # `delete`: what a first run left goes
        dataset = client.datasets.get(dataset.address)
        show_boxes(client, dataset, folder)
        print("ready:", dataset.address, "splits", dataset.splits, "rows", dataset.info.rows)


if __name__ == "__main__":
    main(*sys.argv[1:2])
