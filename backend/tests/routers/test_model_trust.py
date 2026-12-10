"""What a runtime may read, whom it works for, and how much: it receives the inputs of the people who call a model and
runs code the platform does not control."""

from collections.abc import Callable, Iterator

import pytest

from app.config import settings
from app.main import app
from app.serving import MemoryRateLimiter, get_rate_limiter
from tests.routers.test_access_tokens import bearer
from tests.routers.test_access_tokens import program as program
from tests.routers.test_model_calls import CONTRACT, PREDICT, RUNTIMES, claim, served, work
from tests.routers.test_model_calls import quick as quick
from tests.routers.test_model_runtimes import register
from tests.routers.test_model_versions import ADDRESS, CODE
from tests.routers.test_models import create, share

__all__ = ["program", "quick"]


@pytest.fixture(autouse=True)
def limiter() -> Iterator[MemoryRateLimiter]:
    memory = MemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: memory
    yield memory
    app.dependency_overrides.pop(get_rate_limiter, None)


async def a_token(client, scope: str = "model") -> str:
    response = await client.post("/api/tokens", json={"name": "box", "scope": scope})
    assert response.status_code == 201, response.text
    return response.json()["token"]


# ---- a token that only serves a model


async def test_a_token_for_a_model_registers_takes_a_call_and_answers_and_nothing_else(
    client, login, program: Callable[[], None]
) -> None:
    login("u1", "ada")
    await create(client)
    assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE, "contract": CONTRACT})).status_code == 201
    secret = await a_token(client)
    caller = await client.post(f"{PREDICT}?wait=0", json={"input": "x"})  # nobody serves it yet
    assert caller.status_code == 409
    program()
    headers = bearer(secret)
    put = await client.put(f"{RUNTIMES}/box", json={"versions": [1]}, headers=headers)
    assert (
        put.status_code == 200 and (await client.post(f"{RUNTIMES}/box/heartbeat", headers=headers)).status_code == 200
    )
    login("u1", "ada")
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    program()
    taken = (await client.post(f"{RUNTIMES}/box/calls/claim", headers=headers)).json()["calls"]
    assert [c["input"] for c in taken] == [{"text": "x"}]
    answered = await client.post(
        f"{RUNTIMES}/box/calls/{taken[0]['id']}/result", json={"output": "pos"}, headers=headers
    )
    assert answered.status_code == 204
    # it reads the versions (to load the weights), and nothing else
    assert (await client.get(f"{ADDRESS}/versions/1", headers=headers)).status_code == 200
    for method, path in (
        ("GET", f"{ADDRESS}/calls/{taken[0]['id']}"),
        ("GET", "/api/models"),
        ("GET", ADDRESS),
        ("POST", f"{PREDICT}"),
        ("POST", f"{ADDRESS}/versions"),
        ("PATCH", ADDRESS),
        ("GET", "/api/datasets"),
        ("GET", "/api/trainers/ada/x"),
        ("GET", "/api/tokens"),
    ):
        refused = await client.request(method, path, json={"input": "x"}, headers=headers)
        assert refused.status_code == 403, (method, path, refused.status_code)


async def test_a_token_for_a_model_cannot_write_a_version(client, login, program) -> None:
    login("u1", "ada")
    await create(client)
    secret = await a_token(client)
    program()
    refused = await client.post(f"{ADDRESS}/versions", json={"code": CODE}, headers=bearer(secret))
    assert refused.status_code == 403 and "serve a model" in refused.json()["detail"]


# ---- whose program it is


async def test_a_program_of_somebody_who_cannot_edit_serves_only_when_the_model_allows_it(client, login, db) -> None:
    await served(client, login)
    await share(db, "ada/sentiment-fr", "u2", "reader")
    login("u2", "bob")
    assert (await client.put(f"{RUNTIMES}/bobs", json={})).status_code == 403
    login("u1", "ada")
    assert (await client.get(ADDRESS)).json()["allow_external_runtimes"] is False
    changed = await client.patch(ADDRESS, json={"allow_external_runtimes": True})
    assert changed.status_code == 200 and changed.json()["allow_external_runtimes"] is True
    login("u2", "bob")
    assert (await client.put(f"{RUNTIMES}/bobs", json={"versions": [1]})).status_code == 200
    assert (await client.post(f"{RUNTIMES}/bobs/heartbeat")).status_code == 200
    login("u1", "ada")
    assert (await client.put(f"{RUNTIMES}/gpu-1", json={"versions": [1]})).status_code == 200


async def test_turning_the_switch_off_stops_what_such_a_program_takes_at_once(client, login, db) -> None:
    await served(client, login)
    await share(db, "ada/sentiment-fr", "u2", "reader")
    assert (await client.patch(ADDRESS, json={"allow_external_runtimes": True})).status_code == 200
    login("u2", "bob")
    assert (await client.put(f"{RUNTIMES}/bobs", json={"versions": [1]})).status_code == 200
    login("u1", "ada")
    assert (await client.patch(ADDRESS, json={"allow_external_runtimes": False})).status_code == 200
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "secret"})).status_code == 202
    login("u2", "bob")
    assert (await client.post(f"{RUNTIMES}/bobs/calls/claim")).status_code == 403
    assert (await client.post(f"{RUNTIMES}/bobs/heartbeat")).status_code == 403


async def test_somebody_who_cannot_see_a_private_model_cannot_serve_it_even_when_it_allows_it(client, login) -> None:
    login("u1", "ada")
    await create(client, visibility="private")
    assert (await client.patch(ADDRESS, json={"allow_external_runtimes": True})).status_code == 200
    login("u2", "bob")
    assert (await client.put(f"{RUNTIMES}/bobs", json={})).status_code == 404


async def test_only_an_editor_changes_the_switch(client, login, db) -> None:
    login("u1", "ada")
    await create(client)
    await share(db, "ada/sentiment-fr", "u2", "reader")
    login("u2", "bob")
    assert (await client.patch(ADDRESS, json={"allow_external_runtimes": True})).status_code == 403


# ---- what a runtime can reach


async def test_a_runtime_cannot_answer_a_call_it_does_not_hold(client, login) -> None:
    await served(client, login)
    assert (await client.put(f"{RUNTIMES}/gpu-2", json={"versions": [1]})).status_code == 200
    first = (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).json()
    held = await claim(client, "gpu-1")
    assert [c["id"] for c in held] == [first["id"]]
    other = await client.post(f"{RUNTIMES}/gpu-2/calls/{first['id']}/result", json={"output": "pos"})
    assert other.status_code == 404  # not its call
    assert (await client.post(f"{RUNTIMES}/gpu-2/calls/{first['id']}/fail", json={"error": "no"})).status_code == 404
    assert (
        await client.post(f"{RUNTIMES}/gpu-1/calls/{first['id']}/result", json={"output": "pos"})
    ).status_code == 204
    assert (
        await client.post(f"{RUNTIMES}/gpu-1/calls/{first['id']}/result", json={"output": "neg"})
    ).status_code == 404


async def test_a_runtime_of_one_model_cannot_touch_the_calls_of_another(client, login) -> None:
    await served(client, login)
    await create(client, name="other")
    assert (
        await client.post("/api/models/ada/other/versions", json={"code": CODE, "contract": CONTRACT})
    ).status_code == 201
    other = "/api/models/ada/other/runtimes"
    assert (await client.put(f"{other}/gpu-1", json={"versions": [1]})).status_code == 200
    call = (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).json()
    assert (await client.post(f"{other}/gpu-1/calls/claim")).json()["calls"] == []  # the call is not for this model
    assert (await client.post(f"{other}/gpu-1/calls/{call['id']}/result", json={"output": "pos"})).status_code == 404
    assert (await client.get(f"/api/models/ada/other/calls/{call['id']}")).status_code == 404


async def test_a_caller_cannot_read_the_call_of_another_person_but_an_editor_can(client, login, db) -> None:
    await served(client, login)
    for user in ("u2", "u3"):
        await share(db, "ada/sentiment-fr", user, "reader")
    login("u2", "bob")
    call = (await client.post(f"{PREDICT}?wait=0", json={"input": "mine"})).json()
    login("u3", "eve")
    assert (await client.get(f"{ADDRESS}/calls/{call['id']}")).status_code == 404
    login("u1", "ada")
    assert (await client.get(f"{ADDRESS}/calls/{call['id']}")).status_code == 200


async def test_a_private_model_is_called_only_by_the_people_who_can_read_it(client, login) -> None:
    login("u1", "ada")
    await create(client, visibility="private")
    login("u2", "bob")
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 404


# ---- how much


async def test_past_a_limit_it_is_a_429_with_a_hint_of_when_to_come_back(client, login, monkeypatch) -> None:
    monkeypatch.setattr(settings, "MODEL_CALLS_PER_MINUTE", 2)
    await served(client, login)
    for _ in range(2):
        assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    refused = await client.post(f"{PREDICT}?wait=0", json={"input": "x"})
    assert refused.status_code == 429 and refused.headers["retry-after"] == "60"


async def test_a_person_has_a_limit_a_day_on_a_model_and_the_model_one_for_everybody(
    client, login, db, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "MODEL_CALLS_PERSON_PER_DAY", 2)
    await served(client, login)
    await share(db, "ada/sentiment-fr", "u2", "reader")
    for _ in range(2):
        assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    refused = await client.post(f"{PREDICT}?wait=0", json={"input": "x"})
    assert refused.status_code == 429 and refused.headers["retry-after"] == "3600"
    login("u2", "bob")  # somebody else is not held back by it...
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    monkeypatch.setattr(settings, "MODEL_CALLS_PER_DAY", 3)  # ...until the model itself is at its limit
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 429


async def test_a_full_queue_says_when_to_try_again(client, login, monkeypatch) -> None:
    monkeypatch.setattr(settings, "MODEL_CALL_QUEUE_MAX", 1)
    await served(client, login)
    assert (await client.post(f"{PREDICT}?wait=0", json={"input": "x"})).status_code == 202
    refused = await client.post(f"{PREDICT}?wait=0", json={"input": "x"})
    assert refused.status_code == 429 and refused.headers["retry-after"] == "5"


async def test_what_a_runtime_says_of_itself_is_kept_as_it_said_it(client, login) -> None:
    await served(client, login, hardware={"kind": "gpu", "gpus": 8}, code_version="9.9")
    seen = (await client.get(f"{RUNTIMES}/gpu-1")).json()
    assert seen["hardware"]["gpus"] == 8 and seen["code_version"] == "9.9"
    assert (await work(client)) == []  # and nothing it said gave it a call that nobody asked for
    assert register is not None
