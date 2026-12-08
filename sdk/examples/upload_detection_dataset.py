"""Puts a dataset of object detection on the platform: 99 photos of COCO128, with their boxes (80 kinds of objects).

The images are what the dataset holds: each file in `train/` or `validation/` is a row, and the split is the folder.
The boxes come along in one file, `annotations.json`: for each photo its objects, each with the number and the name of
its class and its box (x centre, y centre, width and height, as fractions of the image). Then make a task of *detection*
on the dataset in the app and draw, or let a model propose, the boxes.

A version holds 100 files at most (the server's DATASET_VERSION_MAX_FILES): hence 99 photos and one file of boxes, not
one file per photo.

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
from pathlib import Path

from myhug import Client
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
        print("ready:", dataset.address, "splits", dataset.splits, "rows", dataset.info.rows)


if __name__ == "__main__":
    main(*sys.argv[1:2])
