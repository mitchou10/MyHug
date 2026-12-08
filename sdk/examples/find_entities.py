"""Finds the years and the e-mail addresses in a text, for a task of entities with the labels `year` and `email`.

MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/find_entities.py"""

import re

from myhug import Item, Preannotator, PredictTask, serve

PATTERNS = {"year": re.compile(r"\b(?:19|20)\d{2}\b"), "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")}


class Entities(Preannotator):
    name = "ada/entities"
    version = "1.0"
    description = "Years and e-mail addresses, by patterns"
    task_types = ("ner",)
    max_batch = 200

    def predict(self, task: PredictTask, items: list[Item]):
        wanted = [name for name in PATTERNS if name in task.labels]  # only the labels this task has
        return [
            task.entities(
                (m.start(), m.end(), name) for name in wanted for m in PATTERNS[name].finditer(item.text or "")
            )
            for item in items
        ]


if __name__ == "__main__":
    serve(Entities())
