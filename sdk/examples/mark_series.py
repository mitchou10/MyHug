"""Marks time series: a label for the whole series, a description, or the second half as a segment. This one decides
from the size of the series only, which is a stand-in: replace `predict` by your model (Chronos or MOMENT for
anomalies and classes). A series is a file: `item.series.read()` gives its bytes (a CSV or a Parquet file) and
`item.series` says what is known of it (`points`, `time_column`, `freq`, `value_columns`). Places in a series are
**points**, counted from 0.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/mark_series.py

Then, in the annotation space of a task on series, ask `ada/series-marker` to preannotate it."""

from myhug import Failed, Item, Preannotator, PredictTask, serve


class SeriesMarker(Preannotator):
    name = "ada/series-marker"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Marks the second half of each series (a stand-in for a model)"
    task_types = ("timeseries_classification", "timeseries_caption", "timeseries_segments")
    modalities = ("timeseries",)
    max_batch = 16

    def predict(self, task: PredictTask, items: list[Item]):
        label = next(iter(task.labels), None)
        results = []
        for item in items:
            assert item.series is not None  # a task on series gives the series of each row
            points = item.series.points
            if task.type == "timeseries_caption":
                results.append(task.describe([f"A series of {points} points"], confidence=0.5))
            elif label is None:
                results.append(Failed("The task has no label"))
            elif task.type == "timeseries_segments":
                half = points // 2
                results.append(
                    task.segments([(half, points - 1, label)], confidence=0.5)
                    if points - 1 - half >= 1
                    else Failed("The series is too short")
                )
            else:
                results.append(task.multilabel([label]) if task.config.get("multiple") else task.label(label))
        return results


if __name__ == "__main__":
    serve(SeriesMarker())
