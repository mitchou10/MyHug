"""Judges two answers to a prompt: the longer one wins, a tie when they are about as long. Replace `predict` by your
judge (a reward model, or a language model asked which answer is better).

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/judge_pairs.py

Then, in the annotation space of a `preference` task, ask `ada/judge` to preannotate it."""

from myhug import Item, Preannotator, PredictTask, serve


class Judge(Preannotator):
    name = "ada/judge"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Prefers the longer of two answers"
    task_types = ("preference",)
    modalities = ("tabular",)
    max_batch = 32

    def predict(self, task: PredictTask, items: list[Item]):
        first, second = task.config["output_columns"]  # the two columns that hold the answers: A, then B
        results = []
        for item in items:
            row = item.row
            a, b = len(str(row.get(first, ""))), len(str(row.get(second, "")))
            better = "tie" if abs(a - b) <= 0.1 * max(a, b, 1) else ("A" if a > b else "B")
            results.append(task.prefer(better, confidence=0.5, reason=f"{a} against {b} characters"))
        return results


if __name__ == "__main__":
    serve(Judge())
