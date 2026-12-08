"""Flags the cells of a table that are far from the others, for a task of `cell_review` with the label `outlier`.

MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/review_cells.py"""

from myhug import Item, Param, Preannotator, PredictTask, serve


class Outliers(Preannotator):
    name = "ada/outliers"
    version = "1.0"
    description = "A number above a limit is an outlier"
    task_types = ("cell_review",)
    params = (Param("limit", "number", default=1000, description="Above this, a number is flagged"),)

    def predict(self, task: PredictTask, items: list[Item]):
        results = []
        for item in items:
            flagged = [
                (column, "outlier")
                for column, value in item.row.items()  # the cells by the name of their column
                if isinstance(value, int | float) and value > task.params["limit"]
            ]
            results.append(task.cells(flagged))
        return results


if __name__ == "__main__":
    serve(Outliers())
