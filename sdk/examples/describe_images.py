"""Says what the images are, by their size and their shape. Replace `predict` by your model (CLIP to choose a label,
BLIP or Florence-2 to describe, a VQA model to answer).

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/describe_images.py

Then, in the annotation space of a task on images, ask `ada/shapes` to preannotate it."""

from myhug import Failed, Item, Preannotator, PredictTask, serve


class Shapes(Preannotator):
    name = "ada/shapes"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Tells a wide image from a tall one"
    task_types = ("image_classification", "image_caption")
    modalities = ("image",)
    max_batch = 16

    def predict(self, task: PredictTask, items: list[Item]):
        results = []
        for item in items:
            assert item.image is not None  # a task on images gives the image of each row
            width, height = item.image.width, item.image.height
            if width is None or height is None:  # a file the platform could not read
                results.append(Failed("The image has no size"))
                continue
            shape = "wide" if width >= height else "tall"
            if task.type == "image_caption":
                results.append(task.describe([f"A {shape} image of {width} by {height} pixels"]))
            elif shape not in task.labels:
                results.append(Failed(f"The task has no label {shape!r}"))
            elif task.config.get("multiple"):
                results.append(task.multilabel([shape]))
            else:  # `item.image.read()` is the file itself: that is what a model reads
                results.append(task.label(shape, confidence=0.9))
        return results


if __name__ == "__main__":
    serve(Shapes())
