"""What a trainer may read, whom it works for, and how much: it receives the answers and runs code the platform does
not control."""

from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import text

from app.config import settings
from app.main import app
from app.serving import MemoryRateLimiter, get_rate_limiter
from tests.routers.test_access_tokens import program as program
from tests.routers.test_annotations import make
from tests.routers.test_trainers import register, url
from tests.routers.test_training_results import end, trained
from tests.routers.test_trainings import answer_all, launch, ready, small, started, work

__all__ = ["program", "ready", "small", "work"]


@pytest.fixture(autouse=True)
def limiter() -> Iterator[MemoryRateLimiter]:
    memory = MemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: memory
    yield memory
    app.dependency_overrides.pop(get_rate_limiter, None)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def a_token(client, scope: str = "trainer") -> str:
    response = await client.post("/api/tokens", json={"name": "worker", "scope": scope})
    assert response.status_code == 201, response.text
    return response.json()["token"]


async def set_dataset(db, **columns) -> None:
    sets = ", ".join(f"{name} = {value!r}" for name, value in columns.items())
    await db.execute(text(f"UPDATE datasets SET {sets}"))
    await db.commit()


async def somebody_elses_trainer(client, login, db):
    await set_dataset(db, visibility="public")
    login("u2", "bob")
    await register(client, owner="bob", shared=True)
    login("u1", "ada")
    task = await make(client)
    await answer_all(client, task)
    return task


# ---- what leaves the dataset


async def test_the_answers_do_not_go_to_a_trainer_somebody_else_runs_unless_the_dataset_allows_trainers(
    client, ready, small, login, db
) -> None:
    task = await somebody_elses_trainer(client, login, db)
    refused = await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "bob/tfidf"})
    assert refused.status_code == 403 and "somebody else" in refused.json()["detail"]
    await set_dataset(db, allow_external_preannotators=True)  # the switch of preannotators is not this one
    assert (await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "bob/tfidf"})).status_code == 403
    changed = await client.patch("/api/datasets/ada/movie-reviews", json={"allow_external_trainers": True})
    assert changed.status_code == 200 and changed.json()["allow_external_trainers"] is True
    assert (await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "bob/tfidf"})).status_code == 201


async def test_a_private_dataset_goes_only_to_a_trainer_that_the_person_who_launches_runs(
    client, ready, small, login, db
) -> None:
    task = await somebody_elses_trainer(client, login, db)
    await set_dataset(db, allow_external_trainers=True, visibility="private")
    refused = await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "bob/tfidf"})
    assert refused.status_code == 403 and "private" in refused.json()["detail"]
    await register(client)  # ada's own trainer
    assert (await launch(client, task)).status_code == 201


async def test_taking_the_switch_back_fails_the_job_before_the_trainer_is_given_anything(
    client, ready, small, login, db
) -> None:
    task = await somebody_elses_trainer(client, login, db)
    await set_dataset(db, allow_external_trainers=True)
    launched = await client.post(f"/api/tasks/{task['id']}/trainings", json={"trainer": "bob/tfidf"})
    assert launched.status_code == 201
    await set_dataset(db, allow_external_trainers=False)
    login("u2", "bob")
    assert (await client.post(url("tfidf", "bob", "/claim"))).json()["job"] is None
    login("u1", "ada")
    job = (await client.get(f"/api/trainings/{launched.json()['id']}")).json()
    assert job["status"] == "failed" and "somebody else" in job["error"]


async def test_only_those_who_edit_the_dataset_change_what_leaves_it(client, ready, login, db) -> None:
    from tests.routers.test_datasets import share

    await share(db, "ada/movie-reviews", "u2", "annotator")
    login("u2", "bob")
    changed = await client.patch("/api/datasets/ada/movie-reviews", json={"allow_external_trainers": True})
    assert changed.status_code == 403


async def test_the_files_do_not_hold_more_than_the_limit(client, ready, small, monkeypatch) -> None:
    monkeypatch.setattr(settings, "TRAINING_MAX_BYTES", 100)
    await register(client)
    task = await make(client)
    await answer_all(client, task)
    refused = await launch(client, task)
    assert refused.status_code == 422 and "train on fewer rows" in refused.json()["detail"]
    assert (await client.get(f"/api/tasks/{task['id']}/trainings")).json() == []  # nothing is kept of it


# ---- how much


async def test_a_person_has_a_limited_number_of_trainings_a_day_on_all_their_tasks(
    client, ready, small, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "TRAINING_MAX_JOBS_PER_PERSON_PER_DAY", 1)
    task, job = await started(client)
    await client.post(f"/api/trainings/{job['id']}/stop")
    again = await launch(client, task)
    assert again.status_code == 429


# ---- a token that only serves trainers


async def test_a_token_for_trainers_registers_takes_a_job_and_sends_progress_and_nothing_else(
    client, ready, small, login, program: Callable[[], None]
) -> None:
    task = await make(client)
    await answer_all(client, task)
    secret = await a_token(client)
    await register(client)
    assert (await launch(client, task)).status_code == 201
    program()
    headers = bearer(secret)
    taken = await client.post(url("tfidf", "ada", "/claim"), headers=headers)
    assert taken.status_code == 200 and taken.json()["data"]["train"]["rows"] == 5
    job = taken.json()["job"]
    sent = await client.post(
        url("tfidf", "ada", f"/jobs/{job}/progress"),
        json={"lease": taken.json()["lease"], "step": "x"},
        headers=headers,
    )
    assert sent.status_code == 200
    assert (await client.put(url("other", "ada"), json={"task_types": ["ner"]}, headers=headers)).status_code == 200
    assert (await client.post(url("other", "ada", "/heartbeat"), headers=headers)).status_code == 200
    for method, path in (
        ("GET", f"/api/tasks/{task['id']}"),
        ("GET", f"/api/tasks/{task['id']}/rows?split=train"),
        ("GET", "/api/datasets/ada/movie-reviews"),
        ("GET", "/api/datasets"),
        ("GET", f"/api/tasks/{task['id']}/trainings"),
        ("POST", f"/api/tasks/{task['id']}/trainings"),
        ("POST", f"/api/trainings/{job}/stop"),
        ("GET", "/api/models"),
        ("GET", "/api/preannotators"),
        ("GET", "/api/trainers?dataset=ada/movie-reviews"),
    ):
        response = await client.request(method, path, headers=headers, json={} if method == "POST" else None)
        assert response.status_code == 403, (method, path, response.status_code)


async def test_a_token_for_trainers_works_for_its_owner_only(client, login, program) -> None:
    login("u1", "ada")
    secret = await a_token(client)
    program()
    headers = bearer(secret)
    assert (await client.put(url("x", "bob"), json={"task_types": ["ner"]}, headers=headers)).status_code == 403
    assert (await client.get(url("x", "bob"), headers=headers)).status_code == 404


async def test_a_token_for_preannotators_does_not_reach_the_trainers(client, login, program) -> None:
    login("u1", "ada")
    secret = await a_token(client, "preannotator")
    program()
    assert (await client.get("/api/trainers", headers=bearer(secret))).status_code == 403


# ---- the lease is the right to send a result


async def test_a_trainer_cannot_end_a_job_with_the_lease_of_another_or_a_job_of_another_trainer(
    client, ready, small, store, login
) -> None:
    task, job, lease, _ = await trained(client, store)
    done = await end(client, job["id"], "00000000-0000-0000-0000-000000000000")
    assert done.status_code in (403, 409, 422)
    login("u2", "bob")
    await register(client, owner="bob", shared=True)
    stolen = await client.post(
        url("tfidf", "bob", f"/jobs/{job['id']}/result"), json={"lease": lease, "predictions": []}
    )
    assert stolen.status_code in (403, 404)
    assert (await client.get(f"/api/trainings/{job['id']}")).status_code == 404  # nor does bob see the job


# ---- a model made from a private dataset


async def test_a_model_trained_on_a_private_dataset_is_made_public_only_when_it_is_confirmed(
    client, ready, small, store, db
) -> None:
    _, job, lease, _ = await trained(client, store)
    assert (await end(client, job["id"], lease)).status_code == 200
    model = "/api/models/ada/movie-reviews-sentiment"
    assert (await client.patch(model, json={"visibility": "private"})).status_code == 200
    await set_dataset(db, visibility="private")
    refused = await client.patch(model, json={"visibility": "public"})
    assert refused.status_code == 409 and "ada/movie-reviews" in refused.json()["detail"]
    assert (await client.get(model)).json()["visibility"] == "private"
    confirmed = await client.patch(model, json={"visibility": "public", "confirm_private_training": True})
    assert confirmed.status_code == 200 and confirmed.json()["visibility"] == "public"


async def test_a_model_trained_on_a_public_dataset_is_made_public_without_asking(
    client, ready, small, store, db
) -> None:
    await set_dataset(db, visibility="public")
    _, job, lease, _ = await trained(client, store)
    assert (await end(client, job["id"], lease)).status_code == 200
    model = "/api/models/ada/movie-reviews-sentiment"
    assert (await client.patch(model, json={"visibility": "private"})).status_code == 200
    assert (await client.patch(model, json={"visibility": "public"})).status_code == 200
