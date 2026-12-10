"""The calls to a model: they wait in a queue, a runtime that serves the version takes them one by one."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.db import get_db
from app.main import app
from app.models import ModelCall, ModelRuntime
from app.serving import MemoryRateLimiter, get_rate_limiter
from tests.routers.test_model_runtimes import RUNTIMES, register
from tests.routers.test_model_versions import ADDRESS, CODE
from tests.routers.test_models import create, share

CONTRACT = {
    "input": [{"name": "text", "kind": "text"}],
    "output": {"task": "classification", "labels": ["pos", "neg"]},
    "params": [{"name": "threshold", "type": "number", "default": 0.5, "min": 0, "max": 1}],
}
PREDICT = f"{ADDRESS}/predict"


@pytest.fixture(autouse=True)
async def a_session_each(db):
    """The caller and the runtime act at the same time: each request has its own session, as in production."""
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def fresh():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = fresh
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
def quick(monkeypatch) -> Iterator[None]:
    limiter = MemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    monkeypatch.setattr(settings, "MODEL_CALL_WAIT_SECONDS", 3)
    monkeypatch.setattr(settings, "MODEL_CALL_CLAIM_SECONDS", 3)
    yield
    app.dependency_overrides.pop(get_rate_limiter, None)


async def served(client, login, **runtime) -> None:
    """A model with two versions (the first with a contract) and a runtime that serves them."""
    login("u1", "ada")
    await create(client)
    assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE, "contract": CONTRACT})).status_code == 201
    assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE, "contract": CONTRACT})).status_code == 201
    await register(client, versions=[1, "latest"], **runtime)


async def claim(client, runtime: str = "gpu-1") -> list[dict]:
    response = await client.post(f"{RUNTIMES}/{runtime}/calls/claim")
    assert response.status_code == 200, response.text
    return response.json()["calls"]


async def work(client, output=None, runtime: str = "gpu-1") -> list[dict]:
    """What a runtime does: takes the calls (waiting for them) and answers each one."""
    taken = await claim(client, runtime)
    for call in taken:
        done = await client.post(
            f"{RUNTIMES}/{runtime}/calls/{call['id']}/result", json={"output": output or {"label": "pos"}}
        )
        assert done.status_code == 204, done.text
    return taken


async def test_a_call_waits_for_a_runtime_and_gets_its_answer(client, login) -> None:
    await served(client, login)
    asked, taken = await asyncio.gather(client.post(PREDICT, json={"input": {"text": "super"}}), work(client))
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert body["output"] == {"label": "pos"} and body["version"] == 2 and body["call"] and body["took_ms"] >= 0
    assert taken[0]["input"] == {"text": "super"} and taken[0]["version"] == 2
    assert taken[0]["params"] == {"threshold": 0.5}  # the default fills the rest
    got = (await client.get(f"{ADDRESS}/calls/{body['call']}")).json()
    assert got["status"] == "done" and got["output"] == {"label": "pos"} and got["ran_ms"] is not None


async def test_a_single_field_takes_the_value_alone_and_a_version_can_be_asked_for(client, login) -> None:
    await served(client, login)
    asked, taken = await asyncio.gather(client.post(PREDICT, json={"input": "super", "version": 1}), work(client))
    assert asked.status_code == 200 and asked.json()["version"] == 1
    assert taken[0]["input"] == {"text": "super"}


async def test_wait_zero_gives_the_id_at_once_and_the_result_is_read_later(client, login) -> None:
    await served(client, login)
    asked = await client.post(f"{PREDICT}?wait=0", json={"input": "super"})
    assert asked.status_code == 202, asked.text
    call = asked.json()
    assert call["status"] == "queued" and call["output"] is None and call["version"] == 2
    assert (await client.get(f"{ADDRESS}/calls/{call['id']}")).json()["status"] == "queued"
    await work(client)
    got = (await client.get(f"{ADDRESS}/calls/{call['id']}")).json()
    assert got["status"] == "done" and got["output"] == {"label": "pos"} and got["took_ms"] is not None


async def test_a_call_not_answered_in_time_is_a_202_and_the_wait_is_bounded(client, login) -> None:
    await served(client, login)
    asked = await client.post(f"{PREDICT}?wait=0.3", json={"input": "super"})
    assert asked.status_code == 202 and asked.json()["status"] == "queued"
    assert (await client.post(f"{PREDICT}?wait=-1", json={"input": "x"})).status_code == 422
    assert (await client.post(f"{PREDICT}?wait=9999", json={"input": "x"})).status_code == 422


async def test_what_the_contract_refuses_is_refused_before_it_is_queued(client, login, db) -> None:
    await served(client, login)
    for body in (
        {"input": {}},
        {"input": {"text": 3}},
        {"input": {"text": "x", "other": 1}},
        {"input": "x", "params": {"threshold": 2}},
        {"input": "x", "params": {"colour": "red"}},
    ):
        assert (await client.post(f"{PREDICT}?wait=0", json=body)).status_code == 422, body
    assert (await db.scalars(select(ModelCall))).all() == []


async def test_no_runtime_online_is_a_409_at_once(client, login, db) -> None:
    await served(client, login)
    await db.execute(update(ModelRuntime).values(last_seen_at=datetime(2020, 1, 1, tzinfo=UTC)))
    await db.commit()
    asked = await client.post(PREDICT, json={"input": "x"})
    assert asked.status_code == 409 and "not there" in asked.json()["detail"]
    assert (await db.scalars(select(ModelCall))).all() == []


async def test_a_runtime_that_does_not_serve_the_version_is_not_given_the_call(client, login) -> None:
    login("u1", "ada")
    await create(client)
    for _ in range(2):
        await client.post(f"{ADDRESS}/versions", json={"code": CODE, "contract": CONTRACT})
    await register(client, versions=[1])
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x", "version": 2})).status_code == 409
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x", "version": 1})).status_code == 202
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x", "version": 9})).status_code == 404


async def test_a_runtime_takes_only_the_calls_it_serves_and_no_more_than_max_calls(client, login) -> None:
    await served(client, login, max_calls=2)
    for _ in range(3):
        assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    first = await claim(client)
    assert len(first) == 2
    assert await claim(client) == []  # two are held: nothing more until one is answered
    await client.post(f"{RUNTIMES}/gpu-1/calls/{first[0]['id']}/result", json={"output": {"label": "pos"}})
    assert len(await claim(client)) == 1


async def test_an_answer_that_breaks_the_contract_fails_the_call(client, login) -> None:
    await served(client, login)
    call = (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).json()
    (taken,) = await claim(client)
    bad = await client.post(f"{RUNTIMES}/gpu-1/calls/{taken['id']}/result", json={"output": {"label": "maybe"}})
    assert bad.status_code == 422
    got = (await client.get(f"{ADDRESS}/calls/{call['id']}")).json()
    assert got["status"] == "failed" and got["output"] is None and got["error"]


async def test_a_runtime_that_fails_a_call_gives_the_reason_to_the_caller(client, login) -> None:
    await served(client, login)

    async def fail() -> None:
        (taken,) = await claim(client)
        done = await client.post(f"{RUNTIMES}/gpu-1/calls/{taken['id']}/fail", json={"error": "out of memory"})
        assert done.status_code == 204

    asked, _ = await asyncio.gather(client.post(PREDICT, json={"input": "x"}), fail())
    assert asked.status_code == 502 and "out of memory" in asked.json()["detail"]


async def test_an_expired_lease_gives_the_call_to_the_next_claim_then_it_fails(client, login, db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "MODEL_CALL_MAX_TRIES", 2)
    await served(client, login)
    call = (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).json()
    # a runtime that holds a call and goes quiet: the others see the lease run out
    for name in ("gpu-1", "gpu-2"):
        await register(client, name, versions=[1, "latest"])
        assert [c["id"] for c in await claim(client, name)] == [call["id"]]
        await db.execute(update(ModelCall).values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        await db.commit()
    await register(client, "gpu-3", versions=[1, "latest"])
    assert await claim(client, "gpu-3") == []
    got = (await client.get(f"{ADDRESS}/calls/{call['id']}")).json()
    assert got["status"] == "failed" and "in time" in got["error"]


async def test_a_heartbeat_renews_the_lease_of_the_calls_a_runtime_holds(client, login, db) -> None:
    await served(client, login)
    await client.post(f"{PREDICT}?wait=0", json={"input": "x"})
    await claim(client)
    soon = datetime.now(UTC) + timedelta(seconds=1)
    await db.execute(update(ModelCall).values(lease_expires_at=soon))
    await db.commit()
    assert (await client.post(f"{RUNTIMES}/gpu-1/heartbeat")).status_code in (200, 204)
    db.expire_all()
    call = (await db.scalars(select(ModelCall))).one()
    assert call.lease_expires_at > soon + timedelta(seconds=10)


async def test_an_input_larger_than_any_runtime_takes_is_refused(client, login) -> None:
    await served(client, login, max_input_bytes=20)
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x" * 50})).status_code == 413
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202


async def test_the_queue_is_bounded(client, login, monkeypatch) -> None:
    monkeypatch.setattr(settings, "MODEL_CALL_QUEUE_MAX", 2)
    await served(client, login)
    for _ in range(2):
        assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 429


async def test_who_can_read_a_call_and_who_can_answer_it(client, login, db) -> None:
    await served(client, login)
    await share(db, "ada/sentiment-fr", "u2", "reader")
    login("u2", "bob")
    call = (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).json()
    assert (await client.get(f"{ADDRESS}/calls/{call['id']}")).status_code == 200  # the one who asked
    login("u1", "ada")
    assert (await client.get(f"{ADDRESS}/calls/{call['id']}")).status_code == 200  # an editor
    await share(db, "ada/sentiment-fr", "u3", "reader")
    login("u3", "eve")
    assert (await client.get(f"{ADDRESS}/calls/{call['id']}")).status_code == 404
    assert (await client.post(f"{RUNTIMES}/gpu-1/calls/claim")).status_code in (403, 404)
    login("u1", "ada")
    assert (await client.get(f"{ADDRESS}/calls/00000000-0000-0000-0000-000000000000")).status_code == 404


async def test_a_call_is_a_row_and_its_data_is_emptied_after_a_while(client, login, db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "MODEL_CALL_KEEP_SECONDS", 1)
    await served(client, login)
    asked, _ = await asyncio.gather(client.post(PREDICT, json={"input": {"text": "secret"}}), work(client))
    row = (await db.scalars(select(ModelCall))).one()
    assert row.status == "done" and row.requested_by_username == "ada" and row.version_number == 2
    assert row.input == {"text": "secret"} and row.took_ms is not None
    await db.execute(update(ModelCall).values(finished_at=datetime.now(UTC) - timedelta(seconds=30)))
    await db.commit()
    await client.post(f"{PREDICT}?wait=0", json={"input": "x"})  # any new call sweeps the old ones
    db.expire_all()
    old = (await db.scalars(select(ModelCall).where(ModelCall.status == "done"))).one()
    assert old.input is None and old.output is None and old.status == "done"
    assert asked.status_code == 200


async def test_a_model_with_no_runtime_at_all_has_no_endpoint(client, login) -> None:
    login("u1", "ada")
    await create(client)
    assert (await client.post(PREDICT, json={"input": "x"})).status_code in (404, 409, 422)


async def test_the_runtimes_say_how_many_calls_they_took_and_a_model_says_it_has_some(client, login) -> None:
    await served(client, login)
    assert (await client.get(f"{RUNTIMES}/gpu-1")).json()["calls"] == 0
    for _ in range(2):
        assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    assert len(await work(client)) == 1 and len(await work(client)) == 1  # it takes one at a time
    assert (await client.get(f"{RUNTIMES}/gpu-1")).json()["calls"] == 2
    page = (await client.get("/api/models")).json()["items"][0]
    assert page["has_runtimes"] is True
