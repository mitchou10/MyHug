import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.config import settings
from app.models import Trainer, TrainingJob
from tests.routers.test_annotations import answer_url, label, make
from tests.routers.test_dataset_files import work as work
from tests.routers.test_preannotations import ready as ready
from tests.routers.test_trainers import register, url

WORKER = {"X-Api-Key": "worker-key-of-sixteen-characters"}
ANSWERS = [("test", 0, "pos"), ("test", 1, "neg")] + [
    ("train", i, name) for i, name in enumerate(["pos", "neg", "pos", "neg", "pos"])
]  # the dataset has 5 rows in train and 2 in test

__all__ = ["ready", "work"]


@pytest.fixture
def small(monkeypatch) -> None:
    """The dataset of the tests is tiny: the least to learn from is lowered to fit it."""
    monkeypatch.setattr(settings, "TRAINING_MIN_TRAIN_ROWS", 3)
    monkeypatch.setattr(settings, "TRAINING_MIN_HELD_OUT_ROWS", 1)
    monkeypatch.setattr(settings, "TRAINING_MIN_LABEL_EXAMPLES", 1)


async def answer_all(client, task: dict, rows=ANSWERS) -> None:
    for split, row, name in rows:
        done = await client.put(
            answer_url(task, split, row), json={"label_id": label(task, name), "status": "submitted"}
        )
        assert done.status_code == 200, done.text


async def launch(client, task: dict, **changes):
    return await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "ada/tfidf", **changes})


async def claim(client, name: str = "tfidf") -> dict:
    response = await client.post(url(name, "ada", "/claim"))
    assert response.status_code == 200, response.text
    return response.json()


async def progress(client, job: str, lease: str, name: str = "tfidf", **body):
    return await client.post(url(name, "ada", f"/jobs/{job}/progress"), json={"lease": lease, **body})


async def started(client, **changes):
    await register(client)
    task = await make(client)
    await answer_all(client, task)
    response = await launch(client, task, **changes)
    assert response.status_code == 201, response.text
    return task, response.json()


async def test_what_there_is_to_learn_from_is_counted_before_it_starts(client, ready, small) -> None:
    task = await make(client)
    empty = await client.post(f"/api/tasks/{task['id']}/trainings/plan")
    assert empty.status_code == 200 and empty.json()["train_rows"] == 0 and empty.json()["problems"]
    await answer_all(client, task)
    plan = (await client.post(f"/api/tasks/{task['id']}/trainings/plan")).json()
    assert (plan["train_rows"], plan["held_out_rows"], plan["problems"]) == (5, 2, [])  # `test` is held out
    assert plan["labels"] == {"pos": 3, "neg": 2} and plan["holdout"] == {"split": "test"}
    fifth = await client.post(f"/api/tasks/{task['id']}/trainings/plan", json={"fraction": 0.3, "seed": 4})
    again = await client.post(f"/api/tasks/{task['id']}/trainings/plan", json={"fraction": 0.3, "seed": 4})
    assert fifth.json() == again.json() and fifth.json()["held_out_rows"] == 2  # 30% of 7, drawn with a seed
    assert (await client.post(f"/api/tasks/{task['id']}/trainings/plan", json={"split": "nothing"})).json()["problems"]
    assert (
        await client.post(f"/api/tasks/{task['id']}/trainings/plan", json={"split": "test", "fraction": 0.5})
    ).status_code == 422


async def test_there_has_to_be_enough_to_learn_from_and_it_is_told_why(client, ready, monkeypatch) -> None:
    await register(client)
    task = await make(client)
    await answer_all(client, task)
    refused = await launch(client, task)  # the thresholds are the real ones: the dataset is too small
    assert refused.status_code == 422
    assert "rows to train on" in refused.json()["detail"]
    monkeypatch.setattr(settings, "TRAINING_MIN_TRAIN_ROWS", 3)
    monkeypatch.setattr(settings, "TRAINING_MIN_HELD_OUT_ROWS", 1)
    monkeypatch.setattr(settings, "TRAINING_MIN_LABEL_EXAMPLES", 3)
    few = await launch(client, task)
    assert few.status_code == 422 and "neg" in few.json()["detail"]  # 2 examples of `neg` to train on


async def test_a_training_is_queued_with_its_counts_and_one_at_a_time(client, ready, small, db) -> None:
    task, job = await started(client, params={})
    assert (job["status"], job["trainer"], job["train_rows"], job["held_out_rows"]) == ("queued", "ada/tfidf", 5, 2)
    assert job["labels"] == {"pos": 3, "neg": 2} and job["dataset_version"] == 1 and job["declared_metrics"] == {}
    assert (await launch(client, task)).status_code == 409  # one at a time for a task
    assert [j["id"] for j in (await client.get(f"/api/tasks/{task['id']}/trainings")).json()] == [job["id"]]
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["id"] == job["id"]
    # a training ends: another may start
    stopped = await client.post(f"/api/trainings/{job['id']}/stop")
    assert stopped.json()["status"] == "stopped"
    assert (await client.post(f"/api/trainings/{job['id']}/stop")).json()["status"] == "stopped"  # again: nothing
    assert (await launch(client, task)).status_code == 201


async def test_what_is_asked_of_the_trainer_is_checked(client, ready, small, db) -> None:
    await register(
        client,
        params=[{"name": "epochs", "type": "integer", "default": 3, "min": 1, "max": 10}],
        task_types=["classification"],
    )
    task = await make(client)
    await answer_all(client, task)
    assert (await launch(client, task, params={"epochs": 50})).status_code == 422
    assert (await launch(client, task, params={"nothing": 1})).status_code == 422
    assert (await launch(client, task, trainer="ada/nobody")).status_code == 404
    ner = await make(client, name="entities", type="ner", labels=[{"name": "org"}])
    assert (await launch(client, ner)).status_code == 422  # it trains classification only
    await db.execute(update(Trainer).values(last_seen_at=datetime.now(UTC) - timedelta(minutes=10)))
    await db.commit()
    assert (await launch(client, task)).status_code == 409  # not there
    await client.post(url(what="/heartbeat"))
    ok = await launch(client, task, params={"epochs": 5})
    assert ok.status_code == 201 and ok.json()["params"] == {"epochs": 5}
    assert (await client.get("/api/trainers/ada/tfidf")).json()["max_rows"] is None


async def test_a_task_has_a_limited_number_of_trainings_a_day(client, ready, small, monkeypatch) -> None:
    monkeypatch.setattr(settings, "TRAINING_MAX_JOBS_PER_DAY", 2)
    task, job = await started(client)
    await client.post(f"/api/trainings/{job['id']}/stop")
    assert (await launch(client, task)).status_code == 201
    await client.post(f"/api/trainings/{(await client.get(f'/api/tasks/{task["id"]}/trainings')).json()[0]['id']}/stop")
    assert (await launch(client, task)).status_code == 429


async def test_a_trainer_takes_the_job_under_a_lease_and_says_how_it_goes(client, ready, small) -> None:
    task, job = await started(client)
    first = await claim(client)
    assert first["job"] == job["id"] and first["lease"] and first["task"]["type"] == "classification"
    assert {x["name"] for x in first["labels"]} == {"pos", "neg"} and (first["train_rows"], first["held_out_rows"]) == (
        5,
        2,
    )
    assert "answers" not in first and "rows" not in first  # the answers of the held-out rows are never given
    assert (await claim(client))["lease"] is None  # it takes one job at a time
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["status"] == "running"
    one = await progress(client, job["id"], first["lease"], step="epoch 1/3", metrics={"loss": 0.7}, log=["start"])
    assert one.status_code == 200 and one.json() == {"stop": False}
    await progress(
        client, job["id"], first["lease"], step="epoch 2/3", metrics={"loss": 0.4, "val_f1": 0.8}, log=["go"]
    )
    got = (await client.get(f"/api/trainings/{job['id']}")).json()
    assert got["step"] == "epoch 2/3" and got["declared_metrics"] == {"loss": 0.4, "val_f1": 0.8}
    assert got["logs"] == ["start", "go"] and got["started_at"] is not None
    assert (await progress(client, job["id"], "00000000-0000-0000-0000-000000000000")).status_code == 409


async def test_what_a_trainer_says_is_bounded(client, ready, small, monkeypatch) -> None:
    _, job = await started(client)
    lease = (await claim(client))["lease"]
    assert (await progress(client, job["id"], lease, metrics={"bad name": 1.0})).status_code == 422
    assert (await progress(client, job["id"], lease, metrics={"x": "nan"})).status_code == 422
    big = await progress(client, job["id"], lease, log=["x" * 400] * 100)
    assert big.status_code == 413
    monkeypatch.setattr(settings, "TRAINING_MAX_LOG_LINES", 3)
    await progress(client, job["id"], lease, log=["a", "b", "c", "d", "e"][:3])
    await progress(client, job["id"], lease, log=["d", "e"])
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["logs"] == ["c", "d", "e"]  # the last ones
    monkeypatch.setattr(settings, "TRAINING_MAX_METRICS", 2)
    await progress(client, job["id"], lease, metrics={"a": 1, "b": 2})
    assert (await progress(client, job["id"], lease, metrics={"c": 3})).status_code == 422


async def test_a_person_stops_the_job_and_the_trainer_is_told_at_its_next_heartbeat(client, ready, small) -> None:
    _, job = await started(client)
    lease = (await claim(client))["lease"]
    assert (await client.post(url(what="/heartbeat"))).json()["stop"] == []
    stopped = await client.post(f"/api/trainings/{job['id']}/stop")
    assert stopped.json()["status"] == "stopped"
    assert (await client.post(url(what="/heartbeat"))).json()["stop"] == [job["id"]]
    told = await progress(client, job["id"], lease, step="still going")
    assert told.status_code == 200 and told.json() == {"stop": True}  # it stops cleanly: the lease is let go
    assert (await client.post(url(what="/heartbeat"))).json()["stop"] == []
    assert (await progress(client, job["id"], lease)).status_code == 409
    assert (await claim(client))["lease"] is None


async def test_heartbeats_keep_the_lease_and_a_lease_that_ended_gives_the_job_back(client, ready, small, db) -> None:
    _, job = await started(client)
    first = await claim(client)
    past = datetime.now(UTC) - timedelta(seconds=5)
    await db.execute(update(TrainingJob).values(lease_until=past))
    await db.commit()
    await client.post(url(what="/heartbeat"))  # it was there: the lease goes on
    assert (await progress(client, job["id"], first["lease"])).status_code == 200
    await db.execute(update(TrainingJob).values(lease_until=past))
    await db.commit()
    second = await claim(client)  # it did not answer in time: the job goes back and is taken again
    assert second["job"] == job["id"] and second["lease"] != first["lease"]
    assert (await progress(client, job["id"], first["lease"])).status_code == 409  # the old lease is lost


async def test_a_job_that_was_tried_too_often_fails_with_the_reason(client, ready, small, db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "TRAINING_MAX_TRIES", 2)
    monkeypatch.setattr(settings, "WORKER_API_KEY", WORKER["X-Api-Key"])
    _, job = await started(client)
    for _ in range(2):
        assert (await claim(client))["job"] == job["id"]
        await db.execute(update(TrainingJob).values(lease_until=datetime.now(UTC) - timedelta(seconds=5)))
        await db.commit()
        swept = await client.post("/api/internal/dataset-uploads/expire", headers=WORKER)
        assert swept.status_code == 200, swept.text
    got = (await client.get(f"/api/trainings/{job['id']}")).json()
    assert got["status"] == "failed" and got["error"] == "The trainer stopped answering"
    assert (await claim(client))["lease"] is None


async def test_the_sweep_gives_up_a_job_whose_trainer_is_gone_and_one_that_ran_too_long(
    client, ready, small, db, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "WORKER_API_KEY", WORKER["X-Api-Key"])
    task, job = await started(client)
    old = datetime.now(UTC) - timedelta(seconds=settings.TRAINING_ABANDON_AFTER_SECONDS + 60)
    await db.execute(update(Trainer).values(last_seen_at=old))
    await db.commit()
    await client.post("/api/internal/dataset-uploads/expire", headers=WORKER)
    got = (await client.get(f"/api/trainings/{job['id']}")).json()
    assert (got["status"], got["error"]) == ("failed", "The trainer is gone")
    await client.post(url(what="/heartbeat"))
    again = (await launch(client, task)).json()
    await claim(client)
    long_ago = datetime.now(UTC) - timedelta(seconds=settings.TRAINING_MAX_RUNNING_SECONDS + 60)
    await db.execute(update(TrainingJob).where(TrainingJob.id == again["id"]).values(started_at=long_ago))
    await db.commit()
    await client.post("/api/internal/dataset-uploads/expire", headers=WORKER)
    state = await db.scalar(select(TrainingJob.error).where(TrainingJob.id == again["id"]))
    assert state == "The training ran for too long"


async def test_a_trainer_says_it_could_not_do_the_job(client, ready, small) -> None:
    task, job = await started(client)
    lease = (await claim(client))["lease"]
    body = {"lease": lease, "reason": "out of memory"}
    assert (await client.post(url(what=f"/jobs/{job['id']}/fail"), json=body)).status_code == 204
    assert (await client.post(url(what=f"/jobs/{job['id']}/fail"), json=body)).status_code == 409  # lease let go
    got = (await client.get(f"/api/trainings/{job['id']}")).json()
    assert (got["status"], got["error"]) == ("failed", "out of memory")
    assert (await launch(client, task)).status_code == 201  # a failed job does not block the task


async def test_only_those_who_edit_the_dataset_launch_and_only_the_owner_of_the_trainer_takes_jobs(
    client, ready, small, login, db
) -> None:
    from tests.routers.test_datasets import share

    task, job = await started(client)
    await share(db, "ada/movie-reviews", "u2", "annotator")
    login("u2", "bob")
    assert (await client.post(f"/api/tasks/{task['id']}/trainings/plan")).status_code == 403
    assert (await launch(client, task)).status_code == 403
    assert (await client.get(f"/api/trainings/{job['id']}")).status_code == 404
    assert (await client.post(f"/api/trainings/{job['id']}/stop")).status_code == 404
    assert (await client.post(url(what="/claim"))).status_code == 404  # for others the trainer does not exist
    login("u3", "eve")
    assert (await client.get(f"/api/trainings/{job['id']}")).status_code == 404


async def test_a_trainer_run_by_somebody_else_gets_the_rows_only_if_the_dataset_allows_it(
    client, ready, small, login, db
) -> None:
    from tests.routers.test_datasets import share

    await share(db, "ada/movie-reviews", "u2", "maintainer")
    login("u2", "bob")
    await register(client, owner="bob", shared=True)
    login("u1", "ada")
    task = await make(client)
    await answer_all(client, task)
    refused = await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "bob/tfidf"})
    assert refused.status_code == 403 and "somebody else" in refused.json()["detail"]
    await db.execute(
        __import__("sqlalchemy").text("UPDATE datasets SET allow_external_trainers = true, visibility = 'public'")
    )
    await db.commit()
    assert (await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "bob/tfidf"})).status_code == 201


def lines_of(store, key: str) -> list[dict]:
    return [json.loads(line) for line in store.objects[key].data.decode().splitlines()]


def data_keys(store) -> list[str]:
    return sorted(k for k in store.objects if k.startswith("training/") and not k.endswith("/truth.jsonl"))


async def test_the_trainer_is_given_the_rows_to_learn_from_with_their_answers_and_the_held_out_without(
    client, ready, small, store
) -> None:
    _, job = await started(client)
    assert len(data_keys(store)) == 2  # made when the training is launched
    first = await claim(client)
    assert set(first["data"]) == {"train", "held_out"}
    train, held = first["data"]["train"], first["data"]["held_out"]
    assert (train["rows"], held["rows"], train["format"]) == (5, 2, "jsonl")
    assert train["url"].startswith("memory://get/training/") and held["url"] != train["url"]
    rows = lines_of(store, f"training/{job['id']}/train.jsonl")
    assert [(r["split"], r["row_index"], r["text"], r["answer"]) for r in rows] == [
        ("train", 0, "great", {"label": "pos"}),
        ("train", 1, "awful", {"label": "neg"}),
        ("train", 2, "fine", {"label": "pos"}),
        ("train", 3, "bad", {"label": "neg"}),
        ("train", 4, "ok", {"label": "pos"}),
    ]
    held_out = lines_of(store, f"training/{job['id']}/held_out.jsonl")
    assert [(r["split"], r["row_index"], r["text"]) for r in held_out] == [("test", 0, "nice"), ("test", 1, "horrible")]
    assert all("answer" not in r and "label" not in r for r in held_out)  # their answers never leave
    assert b"pos" not in store.objects[f"training/{job['id']}/held_out.jsonl"].data


async def test_the_files_are_what_was_counted_even_if_an_answer_changes_later(client, ready, small, store) -> None:
    task, job = await started(client)
    await client.put(answer_url(task, "train", 0), json={"label_id": label(task, "neg"), "status": "submitted"})
    rows = lines_of(store, f"training/{job['id']}/train.jsonl")
    assert rows[0]["answer"] == {"label": "pos"}  # as it was when the training was launched


async def test_the_files_go_when_the_job_is_over(client, ready, small, store, db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "WORKER_API_KEY", WORKER["X-Api-Key"])
    task, job = await started(client)
    assert len(data_keys(store)) == 2
    await client.post(f"/api/trainings/{job['id']}/stop")
    assert data_keys(store) == []
    again = (await launch(client, task)).json()
    lease = (await claim(client))["lease"]
    assert len(data_keys(store)) == 2
    body = {"lease": lease, "reason": "out of memory"}
    await client.post(url(what=f"/jobs/{again['id']}/fail"), json=body)
    assert data_keys(store) == []
    # a job that is over and left files behind (a crash) is cleaned by the sweep
    await store.put(f"training/{again['id']}/train.jsonl", b"x", "application/x-ndjson")
    await db.execute(
        update(TrainingJob)
        .where(TrainingJob.id == again["id"])
        .values(data_keys=[f"training/{again['id']}/train.jsonl"])
    )
    await db.commit()
    await client.post("/api/internal/dataset-uploads/expire", headers=WORKER)
    assert data_keys(store) == []


async def test_a_kind_of_task_whose_answers_cannot_be_given_yet_is_refused(client, ready, small) -> None:
    await register(client, task_types=["classification", "cell_review"])
    task = await make(client, name="cells", type="cell_review", labels=[{"name": "bad"}], text_column=None)
    refused = await launch(client, task)
    assert refused.status_code in (404, 422)


async def test_how_far_it_is_and_what_it_reported_are_kept_to_draw_a_curve(client, ready, small, monkeypatch) -> None:
    monkeypatch.setattr(settings, "TRAINING_MAX_HISTORY", 2)
    _, job = await started(client)
    lease = (await claim(client))["lease"]
    for n in range(3):
        sent = await progress(
            client, job["id"], lease, step=f"epoch {n}", progress=(n + 1) / 4, metrics={"loss": 1 / (n + 1)}
        )
        assert sent.status_code == 200, sent.text
    await progress(client, job["id"], lease, log=["no number here"])
    seen = (await client.get(f"/api/trainings/{job['id']}")).json()
    assert seen["progress"] == 0.75
    assert [(p["step"], p["metrics"]) for p in seen["history"]] == [
        ("epoch 1", {"loss": 0.5}),
        ("epoch 2", {"loss": 1 / 3}),
    ]
    assert (await progress(client, job["id"], lease, progress=1.5)).status_code == 422


async def test_a_job_says_when_its_trainer_is_gone(client, ready, small, db) -> None:
    _, job = await started(client)
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["trainer_online"] is True
    await db.execute(update(Trainer).values(last_seen_at=datetime.now(UTC) - timedelta(hours=1)))
    await db.commit()
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["trainer_online"] is False
    await client.post(f"/api/trainings/{job['id']}/stop")
    assert (await client.get(f"/api/trainings/{job['id']}")).json()["trainer_online"] is None  # over: nothing to say
