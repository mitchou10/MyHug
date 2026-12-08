"""What a preannotator may read, whom it works for, and how much: it runs code the platform does not control."""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from app.config import settings
from app.main import app
from app.models import Preannotator
from app.serving import MemoryRateLimiter, get_rate_limiter
from tests.routers.test_access_tokens import program as program
from tests.routers.test_annotations import DATASET, label, make
from tests.routers.test_dataset_files import work as work
from tests.routers.test_datasets import share
from tests.routers.test_preannotation_queue import claim, give, proposal, send, started
from tests.routers.test_preannotation_queue import ready as ready
from tests.routers.test_preannotators import register, url

__all__ = ["program", "ready", "work"]


@pytest.fixture(autouse=True)
def limiter() -> Iterator[MemoryRateLimiter]:
    memory = MemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: memory
    yield memory
    app.dependency_overrides.pop(get_rate_limiter, None)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def a_token(client, scope: str = "preannotator") -> str:
    response = await client.post("/api/tokens", json={"name": "worker", "scope": scope})
    assert response.status_code == 201, response.text
    return response.json()["token"]


async def shared_by_bob(client, db, login) -> None:
    """A preannotator of bob's, shared, and bob able to edit ada's dataset: ada may give him her task."""
    await share(db, DATASET, "u2", "maintainer")
    login("u2", "bob")
    assert (await register(client, "theirs", owner="bob", shared=True)).status_code == 200
    login("u1", "ada")


# ---- the rows go to the preannotators of the owner, unless the owner says otherwise


async def test_the_rows_do_not_go_to_a_preannotator_somebody_else_runs_unless_the_dataset_allows_it(
    client, ready, db, login
) -> None:
    await shared_by_bob(client, db, login)
    task = await make(client)
    refused = await give(client, task, preannotator="bob/theirs")
    assert refused.status_code == 403 and "do not go to a preannotator run by somebody else" in refused.text
    assert (await started_own(client, task)).status_code == 201  # her own is always fine
    changed = await client.patch(f"/api/datasets/{DATASET}", json={"allow_external_preannotators": True})
    assert changed.status_code == 200 and changed.json()["allow_external_preannotators"] is True
    assert (await client.get(f"/api/datasets/{DATASET}")).json()["allow_external_preannotators"] is True


async def started_own(client, task):
    await register(client)
    return await give(client, task)


async def test_a_dataset_that_allows_it_gives_its_rows_and_taking_it_back_stops_the_work(
    client, ready, db, login
) -> None:
    await shared_by_bob(client, db, login)
    await client.patch(f"/api/datasets/{DATASET}", json={"allow_external_preannotators": True})
    task = await make(client)
    run = await give(client, task, preannotator="bob/theirs")
    assert run.status_code == 201, run.text
    login("u2", "bob")
    first = await client.post(url("theirs", "bob", "/claim"), json={})
    assert len(first.json()["items"]) == 7
    login("u1", "ada")
    await client.patch(f"/api/datasets/{DATASET}", json={"allow_external_preannotators": False})
    login("u2", "bob")
    second = await client.post(url("theirs", "bob", "/claim"), json={})
    assert second.json()["lease"] is None  # nothing more leaves
    login("u1", "ada")
    seen = (await client.get(f"/api/preannotations/{run.json()['id']}")).json()
    assert seen["status"] == "failed" and "no longer lets this preannotator read its rows" in seen["error"]


async def test_only_those_who_edit_the_dataset_change_what_leaves_it(client, ready, db, login) -> None:
    await share(db, DATASET, "u3", "annotator")
    login("u3", "eve")
    changed = await client.patch(f"/api/datasets/{DATASET}", json={"allow_external_preannotators": True})
    assert changed.status_code in (403, 404)


# ---- a token that only preannotates


async def test_a_token_for_preannotators_registers_takes_work_and_sends_results_and_nothing_else(
    client, ready, login, program: Callable[[], None]
) -> None:
    task, _ = await started(client)
    secret = await a_token(client)
    program()
    headers = bearer(secret)
    batch = await client.post(url("gliner", "ada", "/claim"), json={"limit": 1}, headers=headers)
    assert batch.status_code == 200 and len(batch.json()["items"]) == 1
    item = batch.json()["items"][0]
    pos = label(task, "pos")
    sent = await client.post(
        url("gliner", "ada", "/results"),
        json={"lease": batch.json()["lease"], "proposals": [proposal(item["row_index"], pos, item["split"])]},
        headers=headers,
    )
    assert sent.status_code == 200 and sent.json()["kept"] == 1
    assert (await client.put(url("other", "ada"), json={"task_types": ["ner"]}, headers=headers)).status_code == 200
    assert (await client.post(url("other", "ada", "/heartbeat"), headers=headers)).status_code == 200
    assert (await client.get("/api/preannotators", headers=headers)).status_code == 200
    # nothing else: not the tasks, not the datasets, not the runs, not the rows, not even to read
    for method, path in (
        ("GET", f"/api/tasks/{task['id']}"),
        ("GET", f"/api/tasks/{task['id']}/rows?split=train"),
        ("GET", f"/api/datasets/{DATASET}"),
        ("GET", "/api/datasets"),
        ("GET", f"/api/tasks/{task['id']}/preannotations"),
        ("POST", f"/api/tasks/{task['id']}/preannotations"),
        ("GET", "/api/models"),
    ):
        response = await client.request(method, path, headers=headers, json={} if method == "POST" else None)
        assert response.status_code == 403, (method, path, response.status_code)
        assert "only for preannotators" in response.json()["detail"]


async def test_a_token_for_preannotators_works_for_its_owner_only(client, ready, login, program) -> None:
    secret = await a_token(client)
    program()
    headers = bearer(secret)
    assert (await client.put(url("x", "bob"), json={"task_types": ["ner"]}, headers=headers)).status_code == 403
    assert (await client.get(url("x", "bob"), headers=headers)).status_code == 404


async def test_a_token_may_be_made_only_by_a_person_who_is_logged_in(client, login, program) -> None:
    login("u1", "ada")
    secret = await a_token(client)
    program()
    refused = await client.post("/api/tokens", json={"name": "x", "scope": "preannotator"}, headers=bearer(secret))
    assert refused.status_code == 403


# ---- a preannotator takes only the work it is given


async def test_a_preannotator_cannot_send_results_for_a_lease_it_does_not_hold(client, ready, db, login) -> None:
    task, _ = await started(client)  # ada/gliner has the work
    batch = await claim(client, 2)
    login("u2", "bob")
    await register(client, "mine", owner="bob")
    stolen = await client.post(
        url("mine", "bob", "/results"), json={"lease": batch["lease"], "proposals": [proposal(0, label(task, "pos"))]}
    )
    assert stolen.status_code == 409  # a lease of somebody else's is not found
    assert (await client.post(url("gliner", "ada", "/claim"), json={})).status_code == 404  # nor can he take its work
    assert (await client.post(url("gliner", "ada", "/results"), json={"lease": batch["lease"]})).status_code == 404
    login("u1", "ada")
    kept = await send(client, batch["lease"], [proposal(0, label(task, "pos"), "test")])
    assert kept.status_code == 200 and kept.json()["kept"] == 1  # it still holds it


async def test_a_preannotator_given_to_nobody_sees_nothing(client, ready, db, login) -> None:
    await register(client)
    login("u2", "bob")  # has no right on the private dataset
    await register(client, "mine", owner="bob")
    batch = await client.post(url("mine", "bob", "/claim"), json={})
    assert batch.json()["lease"] is None and batch.json()["items"] == []
    assert (await client.get(f"/api/datasets/{DATASET}")).status_code in (403, 404)


# ---- limits


async def test_a_task_has_a_limited_number_of_runs_a_day(client, ready, login, monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREANNOTATION_MAX_RUNS_PER_DAY", 2)
    await register(client)
    task = await make(client)
    for _ in range(2):
        run = await give(client, task)
        assert run.status_code == 201, run.text
        await client.patch(f"/api/preannotations/{run.json()['id']}", json={"status": "stopped"})
    refused = await give(client, task)
    assert refused.status_code == 429 and "Too many runs" in refused.text


async def test_a_lease_has_at_most_so_many_rows(client, ready, monkeypatch) -> None:
    monkeypatch.setattr(settings, "PREANNOTATION_MAX_LEASE_ITEMS", 2)
    await started(client)
    assert len((await claim(client, 5))["items"]) == 2
    assert len((await claim(client))["items"]) == 2  # without a limit too


async def test_the_results_of_a_batch_are_limited_in_size(client, ready, monkeypatch) -> None:
    task, _ = await started(client)
    batch = await claim(client, 2)
    monkeypatch.setattr(settings, "PREANNOTATION_MAX_RESULT_BYTES", 100)
    big = await send(client, batch["lease"], [proposal(0, label(task, "pos")) | {"confidence": 0.5}] * 3)
    assert big.status_code == 413


async def test_the_lease_does_not_last_for_ever(client, ready, db) -> None:
    await started(client)
    first = await claim(client, 2)
    await db.execute(
        update(Preannotator).values(last_seen_at=datetime.now(UTC))  # it is there: only the lease ends
    )
    from app.models import PreannotationItem

    await db.execute(update(PreannotationItem).values(lease_until=datetime.now(UTC) - timedelta(seconds=1)))
    await db.commit()
    again = await claim(client, 2)
    assert again["lease"] != first["lease"] and len(again["items"]) == 2
