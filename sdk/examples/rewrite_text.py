"""Writes the text each row should give: here, the row in capitals. Replace `predict` by your model (a translation, a
summary, a rewrite).

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/rewrite_text.py

Then, in the annotation space of a `text_to_text` task, ask `ada/shout` to preannotate it. The person corrects the text
instead of writing it."""

from myhug import Failed, Item, Preannotator, PredictTask, serve


class Shout(Preannotator):
    name = "ada/shout"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Gives the text in capitals"
    task_types = ("text_to_text",)
    modalities = ("text",)
    max_batch = 32

    def predict(self, task: PredictTask, items: list[Item]):
        return [
            task.write([item.text.upper()], confidence=0.3) if item.text.strip() else Failed("The text is empty")
            for item in items
        ]


if __name__ == "__main__":
    serve(Shout())
