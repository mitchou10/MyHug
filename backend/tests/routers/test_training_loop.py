"""A model trained on the answers is used to propose answers, and a new training is held to the same rows."""

import pytest

from app.config import settings
from tests.routers.test_annotations import make
from tests.routers.test_preannotation_queue import claim as claim_rows
from tests.routers.test_preannotation_queue import give as give_run
from tests.routers.test_preannotators import register as register_preannotator
from tests.routers.test_trainers import register
from tests.routers.test_training_results import end, send_model
from tests.routers.test_trainings import ANSWERS, answer_all, claim, launch, lines_of, ready, small, work

__all__ = ["ready", "small", "work"]

FIRST_SIX = ANSWERS[:6]  # the two rows of `test` and four of `train`: one row is left to propose


@pytest.fixture(autouse=True)
def worker_key(monkeypatch) -> None:
    from tests.routers.test_trainings import WORKER

    monkeypatch.setattr(settings, "WORKER_API_KEY", WORKER["X-Api-Key"])


async def train(client, store, task: dict, **changes) -> dict:
    """A training of the task, taken, sent and ended."""
    started = await launch(client, task, **changes)
    assert started.status_code == 201, started.text
    taken = await claim(client)
    await send_model(client, store, taken["job"], taken["lease"])
    held = lines_of(store, f"training/{taken['job']}/held_out.jsonl")
    right = [{"key": f"{r['split']}:{r['row_index']}", "prediction": "pos"} for r in held]
    assert (await end(client, taken["job"], taken["lease"], right)).status_code == 200
    return {"id": taken["job"], "held": held}


async def ready_task(client):
    await register(client)
    task = await make(client)
    await answer_all(client, task, FIRST_SIX)
    return task


async def test_a_run_given_to_a_preannotator_can_use_a_version_a_training_made(client, ready, small, store) -> None:
    task = await ready_task(client)
    await train(client, store, task)
    await register_preannotator(client, name="tfidf", task_types=["classification"])
    run = await give_run(
        client,
        task,
        preannotator="ada/tfidf",
        trained={"model": "ada/movie-reviews-sentiment", "version": 1},
    )
    assert run.status_code == 201, run.text
    # the statistics tell it by the model that was trained and its version, not by the program that serves it
    assert (run.json()["model"], run.json()["version"]) == ("ada/movie-reviews-sentiment", "1")
    batch = await claim_rows(client, name="tfidf")
    assert batch["params"]["_model"] == {"name": "ada/movie-reviews-sentiment", "version": 1}
    assert [(i["split"], i["row_index"]) for i in batch["items"]] == [("train", 4)]  # only the row nobody answered


async def test_a_version_that_does_not_exist_or_cannot_be_read_is_refused(client, ready, small, store, login) -> None:
    task = await ready_task(client)
    await train(client, store, task)
    await register_preannotator(client, name="tfidf", task_types=["classification"])
    for trained in (
        {"model": "ada/movie-reviews-sentiment", "version": 9},
        {"model": "ada/nothing", "version": 1},
    ):
        refused = await give_run(client, task, preannotator="ada/tfidf", trained=trained)
        assert refused.status_code in (404, 422), refused.text
    only = await client.post(
        f"/api/tasks/{task['id']}/preannotations",
        json={"model": "x", "trained": {"model": "ada/movie-reviews-sentiment", "version": 1}},
    )
    assert only.status_code == 422  # a version to use is for a run given to a preannotator


async def test_a_training_proposes_a_new_one_once_enough_rows_were_answered_since(client, ready, small, store) -> None:
    task = await ready_task(client)
    job = await train(client, store, task, retrain_after=1)
    listed = (await client.get(f"/api/tasks/{task['id']}/trainings")).json()
    assert (listed[0]["retrain_after"], listed[0]["new_answers"]) == (1, 0)
    await answer_all(client, task, ANSWERS[6:])
    listed = (await client.get(f"/api/tasks/{task['id']}/trainings")).json()
    assert listed[0]["id"] == job["id"] and listed[0]["new_answers"] == 1


async def test_a_new_training_holds_out_the_rows_of_the_old_one_so_the_two_scores_can_be_compared(
    client, ready, small, store
) -> None:
    task = await ready_task(client)
    first = await train(client, store, task, holdout={"fraction": 0.4, "seed": 3})
    held = sorted((r["split"], r["row_index"]) for r in first["held"])
    await answer_all(client, task, ANSWERS[6:])  # a new answer comes in: a draw again would not give the same rows
    plan = await client.post(f"/api/tasks/{task['id']}/trainings/plan", json={"same_as": first["id"]})
    assert plan.status_code == 200, plan.text
    assert plan.json()["held_out_rows"] == len(held) and plan.json()["train_rows"] == 7 - len(held)
    assert plan.json()["holdout"] == {"same_as": first["id"]}
    second = await train(client, store, task, holdout={"same_as": first["id"]})
    again = sorted((r["split"], r["row_index"]) for r in second["held"])
    assert again == held
    versions = (await client.get("/api/models/ada/movie-reviews-sentiment/versions/2")).json()
    assert versions["provenance"]["holdout"] == {"same_as": first["id"]}


async def test_the_same_rows_need_a_training_of_this_task_and_not_another_way_of_holding_out(
    client, ready, small, store
) -> None:
    task = await ready_task(client)
    first = await train(client, store, task)
    both = await client.post(f"/api/tasks/{task['id']}/trainings/plan", json={"same_as": first["id"], "split": "test"})
    assert both.status_code == 422
    other = await make(client, name="Another")
    gone = await client.post(f"/api/tasks/{other['id']}/trainings/plan", json={"same_as": first["id"]})
    assert gone.status_code == 200 and "not of this task" in "; ".join(gone.json()["problems"])
