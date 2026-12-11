"""What comes out of a training: the files of the model as a version, where it comes from, and a score the platform
computes from the predictions on the rows held out. The test plays the trainer, then the worker that scores."""

import pytest
from sqlalchemy import select, update

from app.config import settings
from app.models import ModelEvaluation, TrainingJob
from tests.routers.test_annotations import answer_url, label
from tests.routers.test_trainers import url
from tests.routers.test_trainings import (
    WORKER,
    claim,
    launch,
    lines_of,
    ready,
    small,
    started,
    work,
)

__all__ = ["ready", "small", "work"]

WEIGHTS = b"w" * 600
KEYS = ["test:0", "test:1"]  # the rows held out: the `test` split, answered "pos" and "neg"
RIGHT = [{"key": "test:0", "prediction": "pos"}, {"key": "test:1", "prediction": "neg"}]
HARDWARE = {"device": "gpu", "gpus": [{"name": "A100", "memory_gb": 40}]}


@pytest.fixture(autouse=True)
def worker_key(monkeypatch) -> None:
    monkeypatch.setattr(settings, "WORKER_API_KEY", WORKER["X-Api-Key"])


def result_url(job: str, what: str = "") -> str:
    return url(what=f"/jobs/{job}/result{what}")


async def send_model(client, store, job: str, lease: str, **extra) -> dict:
    """What a trainer does with its files: announces them, sends the parts."""
    body = {"lease": lease, "files": [{"path": "weights/model.bin", "size": len(WEIGHTS)}], **extra}
    announced = await client.post(result_url(job, "/files"), json=body)
    assert announced.status_code == 201, announced.text
    upload = announced.json()
    for file in upload["files"]:
        numbers = list(range(1, file["parts_count"] + 1))
        parts = await client.post(
            result_url(job, "/parts"), json={"lease": lease, "file_id": file["id"], "numbers": numbers}
        )
        assert parts.status_code == 200, parts.text
        for part in parts.json()["parts"]:
            start = (part["number"] - 1) * file["part_size"]
            store.receive(part["url"], WEIGHTS[start : start + file["part_size"]])
    return upload


async def trained(client, store, predictions=RIGHT, **launching) -> tuple[dict, dict, str, str]:
    """A job launched, taken by its trainer, whose files were sent: ready to be ended."""
    task, job = await started(client, **launching)
    taken = await claim(client)
    await send_model(client, store, job["id"], taken["lease"])
    return task, job, taken["lease"], taken["data"]["held_out"]["url"]


async def end(client, job: str, lease: str, predictions=RIGHT, **body):
    return await client.post(result_url(job), json={"lease": lease, "predictions": predictions, **body})


# ---- the version and where it comes from


async def test_the_files_become_a_version_of_a_model_that_says_where_it_comes_from(client, ready, small, store) -> None:
    _, job, lease, _ = await trained(client, store, holdout={"seed": 7})
    done = await end(client, job["id"], lease, seconds=125.5, hardware=HARDWARE, energy_kwh=0.3)
    assert done.status_code == 200, done.text
    made = done.json()
    assert made["model"] == "ada/movie-reviews-sentiment" and made["version"] == 1 and made["evaluation"]
    model = (await client.get("/api/models/ada/movie-reviews-sentiment")).json()
    assert (model["tasks"], model["inputs"], model["trained_on"]) == (
        ["classification"],
        ["text"],
        ["ada/movie-reviews"],
    )
    version = (await client.get("/api/models/ada/movie-reviews-sentiment/versions/1")).json()
    assert version["status"] in ("pending", "ready") and version["files"][0]["path"] == "weights/model.bin"
    assert version["trained_on"] == [  # a link the platform made itself, as for a model registered by hand
        {
            "dataset": "ada/movie-reviews",
            "private": True,
            "version": 1,
            "split": None,
            "task": "classification",
            "annotation": "sentiment",
            "rows": 5,
            "role": "train",
        }
    ]
    # the platform knows what the version takes and gives, from the task it learnt
    assert version["contract"]["input"][0]["kind"] == "text"
    assert version["contract"]["output"]["task"] == "classification"
    assert version["contract"]["output"]["labels"] == ["pos", "neg"] and version["hyperparameters"] is None
    origin = version["provenance"]
    assert origin["training_job"] == job["id"] and origin["dataset"] == "ada/movie-reviews"
    assert (origin["task"], origin["train_rows"], origin["held_out_rows"]) == ("classification", 5, 2)
    assert (origin["trainer"], origin["trainer_version"], origin["holdout"]) == ("ada/tfidf", "1.0", {"split": "test"})
    assert origin["dataset_version"] == 1 and origin["params"] == {}
    # what the trainer says is told apart from what the platform counted
    assert origin["declared"]["seconds"] == 125.5 and origin["declared"]["energy_kwh"] == 0.3
    assert origin["declared"]["hardware"]["gpus"] == [{"name": "A100", "memory_gb": 40.0}]


async def test_the_job_that_is_done_links_to_its_version_and_its_score(client, ready, small, store) -> None:
    _, job, lease, _ = await trained(client, store)
    made = (await end(client, job["id"], lease)).json()
    seen = (await client.get(f"/api/trainings/{job['id']}")).json()
    assert (seen["status"], seen["model"], seen["version"], seen["evaluation"]) == (
        "done",
        "ada/movie-reviews-sentiment",
        1,
        made["evaluation"],
    )
    assert seen["declared"] == {}
    assert (await client.get(f"/api/tasks/{job['task_id']}/trainings")).json()[0]["version"] == 1
    # the lease is not asked for again: no heartbeat has anything to say about it
    assert (await client.post(url(what="/heartbeat"))).json()["stop"] == []
    assert (await client.post(url(what="/claim"))).json()["lease"] is None


async def test_a_second_training_adds_a_version_to_the_same_model(client, ready, small, store) -> None:
    task, job, lease, _ = await trained(client, store, model="sentiment-fr")
    assert (await end(client, job["id"], lease)).json()["model"] == "ada/sentiment-fr"
    again = (await launch(client, task, model="sentiment-fr")).json()
    taken = await claim(client)
    await send_model(client, store, again["id"], taken["lease"])
    second = (await end(client, again["id"], taken["lease"])).json()
    assert second["version"] == 2
    assert len((await client.get("/api/models/ada/sentiment-fr/versions")).json()) == 2


async def test_ending_twice_gives_the_same_result(client, ready, small, store) -> None:
    _, job, lease, _ = await trained(client, store)
    first = (await end(client, job["id"], lease)).json()
    assert (await end(client, job["id"], lease)).json() == first
    assert len((await client.get("/api/models/ada/movie-reviews-sentiment/versions")).json()) == 1


# ---- the score is the platform's


async def test_the_platform_scores_the_predictions_against_the_answers_of_the_rows_held_out(
    client, ready, small, store, db, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "WORKER_API_KEY", WORKER["X-Api-Key"])
    _, job, lease, _ = await trained(client, store)
    made = (await end(client, job["id"], lease, predictions=[{"key": "test:0", "prediction": "neg"}, RIGHT[1]])).json()
    evaluation = (await client.get(f"/api/models/ada/movie-reviews-sentiment/evaluations/{made['evaluation']}")).json()
    assert (evaluation["status"], evaluation["source"], evaluation["task"]) == (
        "pending",
        "predictions",
        "classification",
    )
    assert evaluation["training_job"] == job["id"] and evaluation["dataset"] == "ada/movie-reviews"
    assert evaluation["results"] == {} and evaluation["version"] == 1
    # the worker is given the answers the rows had, not a column of the dataset
    taken = (await client.post(f"/api/internal/model-evaluations/{made['evaluation']}/claim", headers=WORKER)).json()
    assert (taken["claimed"], taken["key_column"], taken["target_column"], taken["prediction_column"]) == (
        True,
        "key",
        "answer",
        "prediction",
    )
    assert lines_of(store, taken["truth"][0]["path"]) == [
        {"key": "test:0", "answer": "pos"},
        {"key": "test:1", "answer": "neg"},
    ]
    assert lines_of(store, taken["predictions"]["path"]) == [
        {"key": "test:0", "prediction": "neg"},
        {"key": "test:1", "prediction": "neg"},
    ]
    scored = await client.post(
        f"/api/internal/model-evaluations/{made['evaluation']}/result",
        headers=WORKER,
        json={"results": {"accuracy": 0.5}, "items": 2},
    )
    assert scored.status_code == 200, scored.text
    done = (await client.get(f"/api/models/ada/movie-reviews-sentiment/evaluations/{made['evaluation']}")).json()
    assert (done["status"], done["results"], done["items"]) == ("done", {"accuracy": 0.5}, 2)
    # the truth is let go of once the score is computed
    await client.post("/api/internal/dataset-uploads/expire", headers=WORKER)
    assert not [k for k in store.objects if k.endswith("/truth.jsonl")]
    row = (await db.execute(select(TrainingJob).where(TrainingJob.id == job["id"]))).scalar_one()
    assert row.truth_key is None and row.status == "done"


async def test_the_trainer_cannot_send_a_score_and_the_predictions_must_be_exact(client, ready, small, store) -> None:
    _, job, lease, _ = await trained(client, store)
    refused = [
        await client.post(result_url(job["id"]), json={"lease": lease, "predictions": RIGHT, "accuracy": 1.0}),
        await end(client, job["id"], lease, predictions=RIGHT[:1]),  # a row without a prediction
        await end(client, job["id"], lease, predictions=[*RIGHT, {"key": "test:9", "prediction": "pos"}]),
        await end(client, job["id"], lease, predictions=[*RIGHT, RIGHT[0]]),  # two for a row
        await end(client, job["id"], lease, predictions=[RIGHT[0], {"key": "test:1", "prediction": "maybe"}]),
        await end(client, job["id"], lease, predictions=[RIGHT[0], {"key": "test:1", "prediction": 1.5}]),
        await end(client, job["id"], lease, predictions=[]),
    ]
    assert [r.status_code for r in refused] == [422] * 7
    # nothing was made, and the trainer can send them again
    assert (await client.get("/api/models/ada/movie-reviews-sentiment/versions")).json() == []
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["status"] == "running"
    assert (await end(client, job["id"], lease)).status_code == 200


async def test_the_answers_to_score_against_are_those_of_the_day_the_job_started(client, ready, small, store) -> None:
    task, job, lease, _ = await trained(client, store)
    corrected = {"label_id": label(task, "neg"), "status": "submitted"}
    assert (await client.put(answer_url(task, "test", 0), json=corrected)).status_code == 200
    made = (await end(client, job["id"], lease)).json()
    truth = next(k for k in store.objects if k.endswith("/truth.jsonl"))
    assert lines_of(store, truth)[0] == {"key": "test:0", "answer": "pos"}
    assert made["evaluation"]


async def test_the_truth_is_never_given_to_the_trainer_and_goes_with_a_job_that_did_not_end(
    client, ready, small, store
) -> None:
    task, job = await started(client)
    taken = await claim(client)
    truth = f"training/{job['id']}/truth.jsonl"
    assert truth in store.objects and all(truth not in d["url"] for d in taken["data"].values())
    await client.post(f"/api/trainings/{job['id']}/stop")
    assert truth not in store.objects


# ---- who and when


async def test_the_files_need_the_lease_and_a_job_that_goes_on(client, ready, small, store) -> None:
    _, job, lease, _ = await trained(client, store)
    other = "00000000-0000-0000-0000-000000000001"
    body = {"lease": other, "files": [{"path": "a.bin", "size": 3}]}
    assert (await client.post(result_url(job["id"], "/files"), json=body)).status_code == 409
    assert (await end(client, job["id"], other)).status_code == 409
    await client.post(f"/api/trainings/{job['id']}/stop")
    assert (await end(client, job["id"], lease)).status_code == 409
    assert (await client.get("/api/models/ada/movie-reviews-sentiment/versions")).json() == []  # made, with no version


async def test_the_files_must_be_sent_before_the_end(client, ready, small, store) -> None:
    task, job = await started(client)
    taken = await claim(client)
    assert (await end(client, job["id"], taken["lease"])).status_code == 422
    await client.post(
        result_url(job["id"], "/files"),
        json={"lease": taken["lease"], "files": [{"path": "w.bin", "size": 10}]},
    )
    missing = await end(client, job["id"], taken["lease"])  # announced and not sent
    assert missing.status_code == 422, missing.text
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["status"] == "running"


async def test_announcing_again_gives_up_the_first_announcement(client, ready, small, store, db) -> None:
    _, job = await started(client)
    taken = await claim(client)
    first = await send_model(client, store, job["id"], taken["lease"])
    second = await send_model(client, store, job["id"], taken["lease"])
    assert first["id"] != second["id"]
    stale = await client.get(f"/api/model-uploads/{first['id']}")
    assert stale.json()["status"] == "aborted"
    assert (await end(client, job["id"], taken["lease"])).status_code == 200


async def test_a_model_that_cannot_take_the_result_is_refused_when_the_training_is_launched(
    client, ready, small, login
) -> None:
    await client.post(
        "/api/models",
        json={"name": "other", "tasks": ["ner"], "inputs": ["text"]},
    )
    task, _ = await started(client, model="fresh")  # a model that does not exist is made by its first result
    await client.post(f"/api/trainings/{(await client.get(f'/api/tasks/{task["id"]}/trainings')).json()[0]['id']}/stop")
    refused = await launch(client, task, model="other")  # it does not do classification
    assert refused.status_code == 422 and "classification" in refused.text
    assert (await launch(client, task, model="Not A Name")).status_code == 422


async def test_the_size_of_the_predictions_is_bounded(client, ready, small, store, monkeypatch) -> None:
    _, job, lease, _ = await trained(client, store)
    monkeypatch.setattr(settings, "TRAINING_MAX_PREDICTIONS_BYTES", 50)
    assert (await end(client, job["id"], lease)).status_code == 413


async def test_the_truth_goes_when_the_score_failed_too(client, ready, small, store, db) -> None:
    _, job, lease, _ = await trained(client, store)
    made = (await end(client, job["id"], lease)).json()
    await db.execute(update(ModelEvaluation).where(ModelEvaluation.id == made["evaluation"]).values(status="failed"))
    await db.commit()
    await client.post("/api/internal/dataset-uploads/expire", headers=WORKER)
    assert not [k for k in store.objects if k.endswith("/truth.jsonl")]
    assert made["version"] == 1


async def test_the_trainer_can_link_the_code_that_trained_the_model(client, ready, small, store) -> None:
    _, job = await started(client)
    taken = await claim(client)
    code = {"url": "https://github.com/ada/mood", "ref": "main", "entrypoint": "train.py"}
    await send_model(client, store, job["id"], taken["lease"], code=code)
    assert (await end(client, job["id"], taken["lease"])).status_code == 200
    version = (await client.get("/api/models/ada/movie-reviews-sentiment/versions/1")).json()
    assert version["code"]["url"] == code["url"] and version["code"]["entrypoint"] == "train.py"
