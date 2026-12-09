import asyncio
import json
import time
from pathlib import Path
from typing import Any

import pytest

from myhug import InvalidArtifact, Job, Param, Stopped, Trainer, aserve_trainer, serve_trainer
from tests.conftest import Driver

TRAIN = [
    {"split": "train", "row_index": i, "text": text, "answer": {"label": label}}
    for i, (text, label) in enumerate(
        [("great film", "pos"), ("awful film", "neg"), ("good fun", "pos"), ("bad", "neg")]
    )
]
HELD = [{"split": "test", "row_index": i, "key": f"test:{i}", "text": t} for i, t in enumerate(["so good", "so bad"])]


class Mood(Trainer):
    name = "ada/mood"
    version = "1.0"
    task_types = ("classification",)
    params = (Param("rounds", "integer", default=2, min=1, max=10),)
    folder: Path

    def train(self, job: Job):
        good = {w for row in job.train if row.label == "pos" for w in row.text.split()}
        for n in range(job.params["rounds"]):
            job.report(step=f"round {n + 1}", progress=(n + 1) / job.params["rounds"], loss=1 / (n + 1), log="going")
        (self.folder / "model.json").write_text(json.dumps(sorted(good)))
        job.predict_validation(
            lambda rows: [job.task.label("pos" if set(r.text.split()) & good else "neg") for r in rows]
        )
        return self.folder


async def serve_it(driver: Driver, trainer: Trainer, **options):
    options: dict[str, Any] = {"poll_every": 0.01, "signals": False, "max_jobs": 1, "energy": False, **options}
    if driver.mode == "sync":
        return await asyncio.to_thread(serve_trainer, trainer, driver.client, **options)  # ty: ignore[invalid-argument-type]
    return await aserve_trainer(trainer, driver.client, **options)  # ty: ignore[invalid-argument-type]


@pytest.fixture
def mood(tmp_path) -> Mood:
    trainer = Mood()
    trainer.folder = tmp_path / "out"
    trainer.folder.mkdir()
    return trainer


def give(platform, **params) -> str:
    task = platform.annotation.add_task()
    return platform.training.give(task, TRAIN, HELD, **{"rounds": 2, **params})


async def test_it_registers_trains_sends_the_model_and_the_predictions_and_leaves(driver, platform, mood) -> None:
    job = give(platform, rounds=3)
    served = await serve_it(driver, mood)
    assert (served.done, served.failed, served.lost) == (1, 0, 0) and served.versions == ["ada/reviews-sentiment@1"]
    entry = platform.training.registry["ada/mood"]
    assert entry["left"] is True
    registered = entry["body"]
    assert (registered["version"], registered["task_types"], registered["max_jobs"]) == ("1.0", ["classification"], 1)
    assert registered["params"][0]["name"] == "rounds" and registered["hardware"]["kind"] in ("cpu", "gpu")
    kept = platform.training.jobs[job]
    assert json.loads(kept["files"]["model.json"]) == ["film", "fun", "good", "great"]  # the files arrived, in parts
    assert kept["result"]["predictions"] == [
        {"key": "test:0", "prediction": "pos"},
        {"key": "test:1", "prediction": "neg"},
    ]
    assert kept["result"]["seconds"] >= 0 and "device" in kept["result"]["hardware"]
    assert "score" not in kept["result"] and "energy_kwh" not in kept["result"]  # not measured: not said
    assert [p["step"] for p in kept["progress"]] == ["round 1", "round 2", "round 3"]
    assert (
        kept["progress"][-1]["progress"] == 1.0
        and kept["progress"][0]["metrics"] == {"loss": 1.0}
        and kept["progress"][0]["log"] == ["going"]
    )


async def test_a_training_that_raises_fails_with_the_reason_and_the_trainer_goes_on(driver, platform, mood) -> None:
    class Broken(Mood):
        def train(self, job):
            raise RuntimeError("out of memory")

    job = give(platform)
    served = await serve_it(driver, Broken())
    assert (served.done, served.failed) == (0, 1)
    assert platform.training.jobs[job]["failure"] == "RuntimeError: out of memory"
    assert platform.training.jobs[job]["result"] is None


async def test_predictions_that_are_not_of_the_task_fail_the_job(driver, platform, mood) -> None:
    class Wrong(Mood):
        def train(self, job):
            (self.folder / "m.bin").write_bytes(b"x")
            job.predict_validation(lambda rows: ["maybe"] * len(rows))

    job = give(platform)
    wrong = Wrong()
    wrong.folder = mood.folder
    served = await serve_it(driver, wrong)
    assert served.failed == 1 and "no label 'maybe'" in platform.training.jobs[job]["failure"]


async def test_a_training_that_gives_no_predictions_or_no_model_fails(driver, platform, mood) -> None:
    class NoPredictions(Mood):
        def train(self, job):
            (self.folder / "m.bin").write_bytes(b"x")
            return self.folder

    class NoModel(Mood):
        def train(self, job):
            return None

    for trainer in (NoPredictions(), NoModel()):
        trainer.folder = mood.folder
        job = give(platform)
        await serve_it(driver, trainer)
        assert platform.training.jobs[job]["failure"].startswith("InvalidArtifact")


async def test_a_job_that_a_person_stopped_ends_where_it_is_without_failing(driver, platform, mood) -> None:
    job = give(platform, rounds=5)
    platform.training.stop.add(job)
    served = await serve_it(driver, mood)
    assert (served.stopped, served.failed, served.done) == (1, 0, 0)
    kept = platform.training.jobs[job]
    assert kept["failure"] is None and kept["result"] is None and len(kept["progress"]) == 1


async def test_a_lease_that_ended_is_not_ours_to_tell(driver, platform, mood) -> None:
    job = give(platform)
    platform.training.lost.add(job)
    served = await serve_it(driver, mood)
    assert (served.lost, served.failed) == (1, 0) and platform.training.jobs[job]["failure"] is None


async def test_a_result_the_platform_refuses_fails_the_job_with_its_reason(driver, platform, mood) -> None:
    job = give(platform)
    platform.training.refuse_result = "test:1 has no prediction"
    served = await serve_it(driver, mood)
    assert served.failed == 1 and "test:1 has no prediction" in platform.training.jobs[job]["failure"]


async def test_it_says_it_is_there_while_it_trains(driver, platform, mood) -> None:
    class Slow(Mood):
        def train(self, job):
            time.sleep(0.15)
            return super().train(job)

    give(platform)
    slow = Slow()
    slow.folder = mood.folder
    await serve_it(driver, slow, heartbeat_every=0.02)
    assert platform.training.heartbeats >= 2


async def test_waiting_for_a_job_is_not_a_failure(driver, platform, mood) -> None:
    stop = asyncio.Event() if driver.mode == "async" else __import__("threading").Event()
    asyncio.get_running_loop().call_later(0.1, stop.set)
    served = await serve_it(driver, mood, max_jobs=None, stop=stop)
    assert (served.done, served.failed) == (0, 0)
    assert platform.training.registry["ada/mood"]["left"] is True


# ---- trying it without a server


def test_a_dry_run_trains_on_a_few_rows_and_checks_the_shape(mood) -> None:
    rows = [("great film", "pos"), ("awful film", "neg"), ("good fun", "pos"), ("bad", "neg"), ("so good", "pos")]
    artifact = mood.dry_run(mood.task("classification", ["pos", "neg"]), rows, {"rounds": 1})
    assert artifact.predictions == ["pos"]  # the last fifth is held out
    kept = mood.dry_run(mood.task("classification", ["pos", "neg"]), rows[:4], validation=["so good", "bad"])
    assert kept.predictions == ["pos", "neg"]


def test_a_dry_run_says_what_is_wrong(mood, tmp_path) -> None:
    task = mood.task("classification", ["pos", "neg"])

    class Short(Mood):
        def train(self, job):
            (self.folder / "m.bin").write_bytes(b"x")
            return self.folder, None

    class Nothing(Mood):
        def train(self, job):
            return self.folder  # an empty folder

    nothing = Nothing()
    nothing.folder = tmp_path / "empty"
    nothing.folder.mkdir()
    with pytest.raises(InvalidArtifact, match="holds no file"):
        nothing.dry_run(task, [("a", "pos"), ("b", "neg")])
    with pytest.raises(ValueError, match="trains classification"):
        mood.dry_run(mood.task("regression"), [("a", 1.0)])


def test_what_a_trainer_says_is_checked() -> None:
    class Nameless(Trainer):
        task_types = ("classification",)

    class Odd(Trainer):
        name = "ada/odd"
        task_types = ("cell_review",)

    with pytest.raises(ValueError, match="owner/name"):
        Nameless().registration()
    with pytest.raises(ValueError, match="cannot train cell_review"):
        Odd().registration()


def test_a_regression_is_predicted_with_numbers(tmp_path) -> None:
    class Mean(Trainer):
        name = "ada/mean"
        task_types = ("regression",)

        def train(self, job):
            mean = sum(r.value for r in job.train) / len(job.train)
            (tmp_path / "m.txt").write_text(str(mean))
            job.predict_validation(lambda rows: [job.task.value(mean) for _ in rows])
            return tmp_path / "m.txt"

    artifact = Mean().dry_run(Mean().task("regression"), [("a", 1.0), ("b", 3.0), ("c", 2.0), ("d", 2.0), ("e", 2.0)])
    assert artifact.predictions == [2.0] and Path(artifact.path).name == "m.txt"
    assert issubclass(Stopped, Exception)


# ---- the examples


def test_the_examples_train_and_give_what_the_platform_takes() -> None:
    from tests.test_preannotator_examples import load

    classifier = load("train_text_classifier").TfidfClassifier()
    sample = [("great film", "pos"), ("awful film", "neg"), ("good fun", "pos"), ("bad boring", "neg")]
    held = ["so good fun", "boring and bad"]
    made = classifier.dry_run(classifier.task("classification", ["pos", "neg"]), sample, {"epochs": 5}, validation=held)
    assert made.predictions == ["pos", "neg"]
    assert json.loads((Path(made.path) / "model.json").read_text())["weights"].keys() == {"pos", "neg"}

    linear = load("train_regression").Linear()
    table = [
        {"columns": ["rooms", "surface"], "values": [n, 10 * n + 5], "answer": {"value": 100.0 * n + 20}}
        for n in range(1, 11)
    ]
    made = linear.dry_run(
        linear.task("regression"),
        table,
        {"epochs": 400},
        validation=[{"columns": ["rooms", "surface"], "values": [11, 115]}],
    )
    assert abs(made.predictions[0] - 1120) < 60


# ---- the model that was trained proposes answers


class Serving(Mood):
    """A trainer that can load what it made: it serves it."""

    loaded: list[Path]

    def load(self, directory: Path):
        self.loaded.append(directory)
        good = set(json.loads((directory / "model.json").read_text()))

        def predict(task, items):
            return [task.label("pos" if set(i.text.split()) & good else "neg") for i in items]

        return predict


async def test_a_trainer_that_loads_its_models_serves_them_for_the_runs_given_to_it(driver, platform, tmp_path) -> None:
    import threading

    platform.catalog.add("models", "ada/reviews-sentiment", {"model.json": json.dumps(["good"]).encode()})
    work = platform.annotation.add_task()
    platform.annotation.give(work, ["so good", "so bad"])
    platform.annotation.params = {"_model": {"name": "ada/reviews-sentiment", "version": 1}}
    trainer = Serving()
    trainer.folder = tmp_path / "out"
    trainer.folder.mkdir()
    trainer.loaded = []
    give(platform, rounds=1)
    stop = threading.Event() if driver.mode == "sync" else asyncio.Event()

    async def watch() -> None:
        for _ in range(500):
            if platform.annotation.results:
                break
            await asyncio.sleep(0.01)
        stop.set()

    watcher = asyncio.create_task(watch())
    await serve_it(driver, trainer, stop=stop, max_jobs=None)
    await watcher
    entry = platform.annotation.registry["ada/mood"]  # the trainer is also registered as a preannotator
    assert entry["body"]["task_types"] == ["classification"] and entry["left"] is True
    sent = platform.annotation.results[0]["proposals"]
    pos, neg = (next(x["id"] for x in work["labels"] if x["name"] == n) for n in ("pos", "neg"))
    assert [p["payload"]["label_id"] for p in sent] == [pos, neg]
    assert len(trainer.loaded) == 1 and trainer.loaded[0].name == "1"  # the version, loaded once


async def test_a_trainer_that_does_not_load_is_not_a_preannotator(driver, platform, mood) -> None:
    give(platform, rounds=1)
    await serve_it(driver, mood)
    assert "ada/mood" not in platform.annotation.registry


def test_a_run_that_does_not_say_which_version_fails_its_items_and_a_version_is_loaded_once(tmp_path) -> None:
    from myhug import Item, PredictTask, Result
    from myhug._served import companion

    trainer = Serving()
    trainer.loaded = []
    (tmp_path / "model.json").write_text("[]")
    served = companion(trainer, lambda address, version: tmp_path)
    task = PredictTask("classification", ["pos", "neg"])
    items = [Item.sample("so good", 0)]
    assert (
        isinstance(failed := served.predict(task, items)[0], Result) and not failed.ok
    )  # nothing says which model to use
    task.params["_model"] = {"name": "ada/m", "version": 3}
    assert all(isinstance(r, Result) and r.ok for r in [*served.predict(task, items), *served.predict(task, items)])
    assert len(trainer.loaded) == 1
