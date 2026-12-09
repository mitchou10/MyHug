"""Trains a text classifier (TF-IDF and a linear model) on the answers of a classification task. Nothing to
install: the model is a few lines of Python. Replace `train` by your own training.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/train_text_classifier.py

Then, on a classification task, ask `ada/tfidf` to train. The platform gives it the rows to learn from and the rows held
out, and scores what it predicts on them: the trainer never sends a score. Try it without a server first:

    python examples/train_text_classifier.py --try

To wrap a GPU training (a fine-tuned encoder, GLiNER, an image classifier), keep the same few lines: read
`job.train`, train, call `job.report(...)` now and then, save the model in a folder, predict `job.validation` and
return the folder."""

import json
import math
import sys
import tempfile
from collections import Counter
from pathlib import Path

from myhug import Job, Param, Row, Trainer, serve_trainer


def words(row: Row) -> list[str]:
    text = row.text or " ".join(str(v) for v in row.get("values", []))
    return [w.strip(".,!?;:\"'()").lower() for w in text.split() if w.strip(".,!?;:\"'()")]


def vector(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    counts = Counter(t for t in tokens if t in idf)
    norm = math.sqrt(sum((c * idf[t]) ** 2 for t, c in counts.items())) or 1.0
    return {t: c * idf[t] / norm for t, c in counts.items()}


class TfidfClassifier(Trainer):
    name = "ada/tfidf"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "TF-IDF and a linear model (a perceptron), in pure Python"
    task_types = ("classification", "row_label")
    max_rows = 50_000
    params = (Param("epochs", "integer", default=10, min=1, max=200, description="Passes over the rows"),)

    def train(self, job: Job) -> Path:
        rows = [(words(r), str(r.label)) for r in job.train]
        documents = Counter(t for tokens, _ in rows for t in set(tokens))
        idf = {t: math.log((1 + len(rows)) / (1 + n)) + 1 for t, n in documents.items()}
        vectors = [(vector(tokens, idf), label) for tokens, label in rows]
        weights: dict[str, dict[str, float]] = {name: {} for name in job.task.labels}
        for epoch in range(job.params["epochs"]):
            mistakes = 0
            for vec, label in vectors:
                scores = {n: sum(w.get(t, 0.0) * x for t, x in vec.items()) for n, w in weights.items()}
                guess = max(scores, key=lambda n: scores[n])
                if guess != label:
                    mistakes += 1
                    for t, x in vec.items():
                        weights[label][t] = weights[label].get(t, 0.0) + x
                        weights[guess][t] = weights[guess].get(t, 0.0) - x
            job.report(step=f"epoch {epoch + 1}/{job.params['epochs']}", loss=mistakes / max(1, len(vectors)))
        out = Path(tempfile.mkdtemp(prefix="tfidf-"))
        (out / "model.json").write_text(json.dumps({"idf": idf, "weights": weights}))

        def predict(rows: list[Row]) -> list[str]:
            made = []
            for row in rows:
                vec = vector(words(row), idf)
                scores = {n: sum(w.get(t, 0.0) * x for t, x in vec.items()) for n, w in weights.items()}
                made.append(job.task.label(max(scores, key=lambda n: scores[n])))
            return made

        job.predict_validation(predict)
        return out


if __name__ == "__main__":
    trainer = TfidfClassifier()
    if "--try" in sys.argv:
        sample = [
            ("great film", "pos"),
            ("awful film", "neg"),
            ("good fun", "pos"),
            ("bad boring", "neg"),
            ("so good", "pos"),
        ]
        print(trainer.dry_run(trainer.task("classification", ["pos", "neg"]), sample, {"epochs": 3}))
    else:
        serve_trainer(trainer)
