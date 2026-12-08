"""Classifies a text as `pos` or `neg` by the words in it. Replace `predict` by your model.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/classify_text.py

Then, in the annotation space of a classification task, ask `ada/mood` to preannotate it."""

from myhug import Failed, Item, Param, Preannotator, PredictTask, serve

GOOD = {"good", "great", "love", "fine", "excellent"}


class Mood(Preannotator):
    name = "ada/mood"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Counts the good words"
    task_types = ("classification",)
    languages = ("en",)
    max_batch = 50
    params = (Param("margin", "number", default=0.0, min=0, max=1, description="How sure to be before saying pos"),)

    def predict(self, task: PredictTask, items: list[Item]):
        results = []
        for item in items:
            text = (item.text or "").strip()
            if not text:
                results.append(Failed("The text is empty"))  # this item only: the others are kept
                continue
            words = text.lower().split()
            share = sum(w.strip(".,!?") in GOOD for w in words) / len(words)
            label = "pos" if share > task.params["margin"] else "neg"
            results.append(task.label(label, confidence=0.5 + min(share, 0.5)))
        return results


if __name__ == "__main__":
    serve(Mood())
