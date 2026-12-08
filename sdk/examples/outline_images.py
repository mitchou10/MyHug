"""Draws shapes on images: a box, an outline, a line or the points of a skeleton. This one puts them on the middle of
the image, which is only a stand-in: replace `predict` by your model (YOLO or DETR for boxes, SAM for outlines, a pose
model for keypoints). Shapes are fractions of the image, from 0 to 1; `item.image.fractions([...])` turns pixels into
fractions.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/outline_images.py

Then, in the annotation space of a task of shapes, ask `ada/outliner` to preannotate it."""

from myhug import Failed, Item, Preannotator, PredictTask, serve


class Outliner(Preannotator):
    name = "ada/outliner"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Draws a shape on the middle of each image (a stand-in for a model)"
    task_types = ("image_detection", "image_segmentation", "image_polyline", "image_keypoints")
    modalities = ("image",)
    max_batch = 16

    def predict(self, task: PredictTask, items: list[Item]):
        label = next(iter(task.labels), None)
        if label is None:
            return [Failed("The task has no label") for _ in items]
        results = []
        for item in items:
            assert item.image is not None  # a task on images gives the image of each row
            if task.type == "image_detection":
                results.append(task.boxes([(0.25, 0.25, 0.75, 0.75, label)], confidence=0.5))
            elif task.type == "image_segmentation":
                results.append(task.polygons([([(0.25, 0.25), (0.75, 0.25), (0.5, 0.75)], label)], confidence=0.5))
            elif task.type == "image_polyline":
                results.append(task.lines([([(0.1, 0.5), (0.5, 0.4), (0.9, 0.5)], label)], confidence=0.5))
            else:  # the same point of one instance, once; `item.image.read()` is the file a model reads
                results.append(task.keypoints([(0, label, 0.5, 0.5)], confidence=0.5))
        return results


if __name__ == "__main__":
    serve(Outliner())
