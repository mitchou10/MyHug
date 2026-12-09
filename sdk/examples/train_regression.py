"""Trains a linear regression on the numeric columns of a table (the answers of a regression task).
Nothing to install.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/train_regression.py

Try it without a server first: `python examples/train_regression.py --try`."""

import json
import sys
import tempfile
from pathlib import Path

from myhug import Job, Param, Row, Trainer, serve_trainer


def numbers(row: Row) -> list[float]:
    return [float(v) for v in row.get("values", []) if isinstance(v, int | float) and not isinstance(v, bool)]


class Linear(Trainer):
    name = "ada/linear"
    version = "1.0"
    description = "Least squares by gradient descent on the numeric columns"
    task_types = ("regression",)
    modalities = ("tabular",)
    params = (
        Param("epochs", "integer", default=200, min=1, max=10_000),
        Param("rate", "number", default=0.05, min=0.0001, max=1),
    )

    def train(self, job: Job) -> Path:
        rows = [(numbers(r), r.value) for r in job.train if r.value is not None]
        width = len(rows[0][0])
        mean = [sum(x[i] for x, _ in rows) / len(rows) for i in range(width)]
        spread = [(sum((x[i] - mean[i]) ** 2 for x, _ in rows) / len(rows)) ** 0.5 or 1.0 for i in range(width)]
        scaled = [([(x[i] - mean[i]) / spread[i] for i in range(width)], y) for x, y in rows]
        weights, bias = [0.0] * width, sum(y for _, y in rows) / len(rows)
        for epoch in range(job.params["epochs"]):
            error_sum = 0.0
            grad, grad_bias = [0.0] * width, 0.0
            for x, y in scaled:
                error = bias + sum(w * v for w, v in zip(weights, x, strict=True)) - y
                error_sum += error * error
                grad_bias += error
                grad = [g + error * v for g, v in zip(grad, x, strict=True)]
            bias -= job.params["rate"] * grad_bias / len(scaled)
            weights = [w - job.params["rate"] * g / len(scaled) for w, g in zip(weights, grad, strict=True)]
            if epoch % 50 == 0:
                job.report(step=f"epoch {epoch + 1}", loss=error_sum / len(scaled))
        out = Path(tempfile.mkdtemp(prefix="linear-"))
        (out / "model.json").write_text(json.dumps({"mean": mean, "spread": spread, "weights": weights, "bias": bias}))

        def predict(rows: list[Row]) -> list[float]:
            made = []
            for row in rows:
                x = numbers(row)
                made.append(
                    job.task.value(
                        bias + sum(w * (v - m) / s for w, v, m, s in zip(weights, x, mean, spread, strict=True))
                    )
                )
            return made

        job.predict_validation(predict)
        return out


if __name__ == "__main__":
    trainer = Linear()
    if "--try" in sys.argv:
        table = [
            {"columns": ["rooms", "surface"], "values": [n, 10 * n + 5], "answer": {"value": 100.0 * n + 20}}
            for n in range(1, 11)
        ]
        print(trainer.dry_run(trainer.task("regression"), table, {"epochs": 300}))
    else:
        serve_trainer(trainer)
