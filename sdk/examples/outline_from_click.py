"""Outlines the object a person clicks, in a few seconds (what SAM does). This one draws a box around the click, which
is only a stand-in: replace `outline` by your model (SAM 2, MobileSAM). A call is one image and what the person points
at, in fractions of the image; `prompt.pixels(image)` gives pixels, `image.read()` the file. The polygon goes back as
fractions too, 3 points at least.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/outline_from_click.py

Then, on a task of boxes or of outlines, the screen offers "Click to outline" while this runs. The person corrects the
polygon like one they drew; nothing is counted for the model, since it proposed nothing."""

from myhug import Failed, Preannotator, serve


class ClickOutliner(Preannotator):
    name = "ada/click-outliner"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Draws a box around a click or inside a box (a stand-in for SAM)"
    task_types = ("image_detection", "image_segmentation")
    modalities = ("image",)
    interactive = True  # it answers calls, one at a time, while a person waits

    def predict(self, task, items):
        return [Failed("This one only answers clicks") for _ in items]  # no batches

    def outline(self, task, image, prompt):
        if prompt.box is not None:
            x1, y1, x2, y2 = prompt.box
        elif prompt.positives:
            x, y = prompt.positives[0].x, prompt.positives[0].y
            x1, y1, x2, y2 = max(0, x - 0.1), max(0, y - 0.1), min(1, x + 0.1), min(1, y + 0.1)
        else:
            return Failed("Click on the object")
        return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


if __name__ == "__main__":
    serve(ClickOutliner())
