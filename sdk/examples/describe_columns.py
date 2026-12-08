"""Describes the columns of a table: the type of its values, its unit, what it means. This one guesses from the name
and the values, which is only a stand-in: replace `predict` by your model (an LLM that reads the names and a few values,
for one). A column comes with a few of its different values, never the whole table.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/describe_columns.py

Then, in the annotation space of a task that describes the columns, ask `ada/columns` to preannotate it."""

import re

from myhug import Failed, Item, Preannotator, PredictTask, serve

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
NUMBER = re.compile(r"^-?\d+([.,]\d+)?$")


class Columns(Preannotator):
    name = "ada/columns"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Guesses the type of a column from its values (a stand-in for a model)"
    task_types = ("column_schema",)
    max_batch = 20

    def predict(self, task: PredictTask, items: list[Item]):
        results = []
        for item in items:
            column = item.column
            assert column is not None  # a task that describes the columns gives the column of each item
            if not column.values:
                results.append(Failed("The column has no value to read"))
            elif all(DATE.match(v) for v in column.values):
                results.append(task.column(item, type="date", formats=["YYYY-MM-DD"], confidence=0.7))
            elif all(NUMBER.match(v) for v in column.values):
                kind = "identifier" if column.name.lower() in ("id", "key") else "number"
                results.append(task.column(item, type=kind, description=f"The {column.name}", confidence=0.6))
            else:
                results.append(task.column(item, type="text", description=f"The {column.name}", confidence=0.5))
        return results


if __name__ == "__main__":
    serve(Columns())
