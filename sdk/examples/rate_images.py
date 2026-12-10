"""Rates each image on the scale of the task, by its size: the more pixels, the higher the note. Replace `predict` by
your model (an aesthetics or a quality model gives a number for an image; a sound, a video or a series is rated the same
way with `audio_rating`, `video_rating` or `timeseries_rating`).

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/rate_images.py

Then, in the annotation space of a task that rates images, ask `ada/pixels` to preannotate it."""

from myhug import Failed, Item, Preannotator, PredictTask, serve

FULL = 1_000_000  # pixels of an image that gets the top of the scale


class Pixels(Preannotator):
    name = "ada/pixels"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Rates an image by its number of pixels"
    task_types = ("image_rating",)
    modalities = ("image",)
    max_batch = 16

    def predict(self, task: PredictTask, items: list[Item]):
        low, high = task.config.get("min", 0), task.config.get("max", 10)  # the scale the task was made with
        step = task.config.get("step", 1)
        results = []
        for item in items:
            assert item.image is not None
            if item.image.width is None or item.image.height is None:
                results.append(Failed("The image has no size"))
                continue
            share = min(1.0, item.image.width * item.image.height / FULL)
            note = low + round(share * (high - low) / step) * step  # on the grid of the scale
            results.append(task.value(note, confidence=0.5))
        return results


if __name__ == "__main__":
    serve(Pixels())
