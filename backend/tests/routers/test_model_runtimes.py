"""The runtimes of a model: programs that serve it and say, by themselves, that they are there."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.config import settings
from app.models import ModelRuntime
from tests.routers.test_model_versions import ADDRESS, CODE
from tests.routers.test_models import create, share

RUNTIMES = f"{ADDRESS}/runtimes"
CONTRACT = {"input": [{"name": "text", "kind": "text"}], "output": {"task": "classification", "labels": ["a", "b"]}}


async def two_versions(client) -> None:
    await create(client)
    for _ in range(2):
        assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE})).status_code == 201


async def register(client, name: str = "gpu-1", **body) -> dict:
    response = await client.put(f"{RUNTIMES}/{name}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


async def test_a_runtime_registers_says_which_versions_it_serves_and_is_there(client, login) -> None:
    login("u1", "ada")
    await two_versions(client)
    assert (await client.get(ADDRESS)).json()["online"] is False
    made = await register(
        client,
        versions=[1, "latest"],
        hardware={"kind": "gpu", "gpus": 1, "gpu_memory_gb": 24},
        max_calls=4,
        max_input_bytes=1_000_000,
        code_version="0.3.1",
    )
    assert made["online"] is True and made["left"] is False and made["owner"] == "ada"
    assert made["serves"] == [1, 2] and made["versions"] == [1, "latest"]
    assert made["max_calls"] == 4 and made["hardware"]["gpus"] == 1 and made["code_version"] == "0.3.1"
    assert made["calls"] == 0
    assert (await client.get(ADDRESS)).json()["has_runtimes"] is True
    model = (await client.get(ADDRESS)).json()
    assert model["online"] is True and model["served_versions"] == [1, 2]
    assert (await client.get(f"{RUNTIMES}/gpu-1")).json()["name"] == "gpu-1"
    page = (await client.get("/api/models")).json()["items"][0]
    assert page["online"] is True and page["served_versions"] == [1, 2]


async def test_the_same_call_twice_changes_nothing_and_a_change_replaces(client, login) -> None:
    login("u1", "ada")
    await two_versions(client)
    first = await register(client, versions=[1])
    again = await register(client, versions=[1])
    assert again["registered_at"] == first["registered_at"] and again["serves"] == [1]
    changed = await register(client, versions=[2], max_calls=3)
    assert changed["serves"] == [2] and changed["max_calls"] == 3
    assert len((await client.get(RUNTIMES)).json()) == 1


async def test_latest_follows_the_newest_version(client, login) -> None:
    login("u1", "ada")
    await two_versions(client)
    await register(client, versions=["latest"])
    assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE})).status_code == 201
    assert (await client.get(ADDRESS)).json()["served_versions"] == [3]
    assert (await client.delete(f"{ADDRESS}/versions/3")).status_code == 204
    assert (await client.get(ADDRESS)).json()["served_versions"] == [2]


async def test_a_version_that_does_not_exist_or_a_bad_body_is_refused(client, login) -> None:
    login("u1", "ada")
    await two_versions(client)
    for body in (
        {"versions": [9]},
        {"versions": []},
        {"versions": [0]},
        {"versions": ["production"]},
        {"max_calls": 0},
        {"max_input_bytes": 0},
        {"hardware": {"kind": "gpu"}},
        {"hardware": {"kind": "cpu", "gpus": 1}},
        {"code_version": "x" * 101},
        {"colour": "red"},
    ):
        assert (await client.put(f"{RUNTIMES}/r", json=body)).status_code == 422, body
    for name in ("Bad Name", "-x"):
        assert (await client.put(f"{RUNTIMES}/{name}", json={})).status_code == 422, name
    assert (await client.get(RUNTIMES)).json() == []


async def test_it_is_offline_after_missed_heartbeats_and_a_heartbeat_brings_it_back(client, login, db) -> None:
    login("u1", "ada")
    await two_versions(client)
    await register(client)
    late = datetime.now(UTC) - timedelta(seconds=settings.TRAINER_ONLINE_AFTER_SECONDS + 30)
    await db.execute(update(ModelRuntime).values(last_seen_at=late))
    await db.commit()
    runtime = (await client.get(f"{RUNTIMES}/gpu-1")).json()
    assert runtime["online"] is False and runtime["left"] is False
    assert (await client.get(ADDRESS)).json()["online"] is False
    assert (await client.get(RUNTIMES, params={"online": True})).json() == []
    assert len((await client.get(RUNTIMES, params={"online": False})).json()) == 1
    beat = await client.post(f"{RUNTIMES}/gpu-1/heartbeat")
    assert beat.status_code == 200 and beat.json()["online"] is True
    assert (await client.get(ADDRESS)).json()["online"] is True


async def test_a_runtime_that_leaves_is_listed_offline_and_must_register_again(client, login) -> None:
    login("u1", "ada")
    await two_versions(client)
    await register(client)
    assert (await client.delete(f"{RUNTIMES}/gpu-1")).status_code == 204
    assert (await client.delete(f"{RUNTIMES}/gpu-1")).status_code == 204  # again: nothing changes
    listed = (await client.get(RUNTIMES)).json()
    assert listed[0]["online"] is False and listed[0]["left"] is True
    assert (await client.post(f"{RUNTIMES}/gpu-1/heartbeat")).status_code == 409
    assert (await client.get(ADDRESS)).json()["online"] is False
    assert (await register(client))["left"] is False  # it came back


async def test_the_list_of_models_can_be_filtered_by_whether_they_are_there(client, login) -> None:
    login("u1", "ada")
    await two_versions(client)
    await create(client, name="quiet")
    await register(client)
    online = (await client.get("/api/models", params={"online": True})).json()
    assert [m["name"] for m in online["items"]] == ["sentiment-fr"] and online["total"] == 1
    offline = (await client.get("/api/models", params={"online": False})).json()
    assert [m["name"] for m in offline["items"]] == ["quiet"]


async def test_a_model_has_several_runtimes_but_not_too_many(client, login, monkeypatch) -> None:
    login("u1", "ada")
    await two_versions(client)
    await register(client, "cpu-1", versions=[1])
    await register(client, "gpu-1", versions=[2])
    assert (await client.get(ADDRESS)).json()["served_versions"] == [1, 2]
    monkeypatch.setattr(settings, "MODEL_RUNTIMES_MAX", 2)
    assert (await client.put(f"{RUNTIMES}/third", json={})).status_code == 409
    assert (await client.put(f"{RUNTIMES}/cpu-1", json={"versions": [1]})).status_code == 200  # a known one is fine


async def test_only_the_people_who_edit_register_and_a_runtime_is_its_registerers(client, login, db) -> None:
    login("u1", "ada")
    await two_versions(client)
    await register(client, max_calls=2)
    await share(db, "ada/sentiment-fr", "u2", "maintainer")
    await share(db, "ada/sentiment-fr", "u3", "reader")
    for user_id in ("u3", "u4"):  # a reader, and somebody with no access
        login(user_id, "someone")
        assert (await client.put(f"{RUNTIMES}/mine", json={})).status_code == 403
        seen = (await client.get(f"{RUNTIMES}/gpu-1")).json()  # what is there is public, what it runs on is not
        assert seen["online"] is True and seen["max_calls"] is None and seen["hardware"] is None
        assert (await client.post(f"{RUNTIMES}/gpu-1/heartbeat")).status_code == 403
    login("u2", "bob")  # a maintainer: may register, but a runtime is its registerer's
    assert (await client.put(f"{RUNTIMES}/gpu-1", json={})).status_code == 403
    assert (await client.post(f"{RUNTIMES}/gpu-1/heartbeat")).status_code == 404
    assert (await client.delete(f"{RUNTIMES}/gpu-1")).status_code == 404
    assert (await client.put(f"{RUNTIMES}/bobs", json={})).status_code == 200
    assert (await client.get(f"{RUNTIMES}/gpu-1")).json()["max_calls"] == 2  # an editor sees the detail


async def test_the_runtimes_go_with_the_model_and_a_private_model_hides_them(client, login) -> None:
    login("u1", "ada")
    await two_versions(client)
    await register(client)
    await client.patch(ADDRESS, json={"visibility": "private"})
    login("u9", "stranger")
    assert (await client.get(RUNTIMES)).status_code == 404
    login("u1", "ada")
    assert (await client.delete(ADDRESS)).status_code == 204
    assert (await client.get(RUNTIMES)).status_code == 404


async def test_a_version_with_no_file_says_what_it_stands_on(client, login) -> None:
    login("u1", "ada")
    await create(client)
    weights = await client.post(f"{ADDRESS}/versions", json={"code": CODE})
    assert weights.json()["stands_on"] == "code"
    served = await client.post(f"{ADDRESS}/versions", json={"stands_on": "served", "contract": CONTRACT})
    assert served.status_code == 201, served.text
    assert served.json()["stands_on"] == "served" and served.json()["status"] == "ready"
    assert served.json()["contract"]["output"]["task"] == "classification"
    endpoint = await client.post(f"{ADDRESS}/versions", json={"stands_on": "endpoint", "contract": CONTRACT})
    assert endpoint.json()["stands_on"] == "endpoint"
    assert (await client.get(f"{ADDRESS}/versions/3")).json()["files"] == []
    await register(client, versions=[2])  # a runtime serves a version of any of these
    assert (await client.get(ADDRESS)).json()["served_versions"] == [2]


async def test_a_version_with_nothing_to_stand_on_is_refused(client, login) -> None:
    login("u1", "ada")
    await create(client)
    for body in (
        {},
        {"stands_on": "served"},  # no contract: nothing says how to call it
        {"stands_on": "weights", "contract": CONTRACT},
        {"code": CODE, "stands_on": "served", "contract": CONTRACT},
    ):
        assert (await client.post(f"{ADDRESS}/versions", json=body)).status_code in (422, 400), body
