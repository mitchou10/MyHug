"""One preannotator for each family of models, written with the adapters. The functions `clip_scores`, `grounding`,
`yolo` and `llm` below are **stubs** that stand for your model (open_clip, transformers, ultralytics, an API...): the
adapters do the rest, and `dry_run` tries each one without the model or the server.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/model_adapters.py

The classes of a detector are mapped to the labels of the task by a parameter, set once when the run is asked:
`person=human, car=vehicle, bus=-` (`-` leaves a class out)."""

import json

from myhug import LLM, Detector, Grounding, Param, Preannotator, ZeroShot, serve


def clip_scores(image: bytes, prompts: list[str]) -> list[float]:
    """Stub: a softmax over the prompts. With open_clip: encode the image and the prompts, then softmax."""
    return [1.0 if i == 0 else 0.0 for i, _ in enumerate(prompts)]


def grounding(image: bytes, prompts: list[str]):
    """Stub: boxes in pixels. With Grounding DINO or OWL-ViT: the prompts are what it is told to look for."""
    return [((10, 10, 110, 60), prompts[0], 0.8)]


def yolo(image: bytes):
    """Stub: `(box, class, score)` in pixels, with the classes of the model."""
    return [((5, 5, 50, 90), "person", 0.9), ((60, 20, 180, 80), "car", 0.7), ((0, 0, 9, 9), "bus", 0.9)]


def llm(prompt: str) -> str:
    """Stub: the text an LLM gives back. With an API: send the prompt, return the text of the reply."""
    return json.dumps({"label": next(line[2:] for line in prompt.splitlines() if line.startswith("- "))})


class Clip(Preannotator):
    name = "ada/clip"
    task_types = ("image_classification",)
    modalities = ("image",)

    def setup(self) -> None:
        self.classify = ZeroShot(clip_scores, template="a photo of a {}")

    def predict(self, task, items):
        return self.classify(task, items)


class Dino(Preannotator):
    name = "ada/dino"
    task_types = ("image_detection",)
    modalities = ("image",)

    def setup(self) -> None:
        self.find = Grounding(grounding, threshold=0.3)

    def predict(self, task, items):
        return self.find(task, items)


class Yolo(Preannotator):
    name = "ada/yolo"
    task_types = ("image_detection",)
    modalities = ("image",)
    params = (Param("classes", "string", "person=human, car=vehicle, bus=-", description="class=label, ..."),)

    def predict(self, task, items):
        return Detector(yolo, task.params["classes"], threshold=0.5)(task, items)


class Mood(Preannotator):
    name = "ada/llm"
    task_types = ("classification", "ner", "qa", "cell_review")

    def setup(self) -> None:
        self.ask = LLM(llm, instructions="You label short texts.")

    def predict(self, task, items):
        return self.ask(task, items)


if __name__ == "__main__":
    serve(Clip())
