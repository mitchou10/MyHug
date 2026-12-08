from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.models import Preannotator
from tests.routers.test_annotations import DATASET, ready
from tests.routers.test_dataset_files import work
from tests.routers.test_datasets import share

__all__ = ["ready", "work"]

NER = {"task_types": ["ner", "classification"], "version": "1.0"}


def url(name: str = "gliner", owner: str = "ada", what: str = "") -> str:
    return f"/api/preannotators/{owner}/{name}{what}"


async def register(client, name: str = "gliner", owner: str = "ada", **changes):
    return await client.put(url(name, owner), json={**NER, **changes})


async def test_a_preannotator_says_what_it_can_do_and_the_same_call_twice_changes_nothing(client, login) -> None:
    login("u1", "ada")
    sent = {
        "task_types": ["ner", "classification", "ner"],
        "modalities": ["text"],
        "languages": ["FR", "en"],
        "max_batch": 32,
        "description": "A model of entities",
        "params": [
            {"name": "threshold", "type": "number", "default": 0.5, "min": 0, "max": 1},
            {"name": "mode", "type": "choice", "choices": ["fast", "exact"], "default": "fast"},
        ],
    }
    first = await client.put(url(), json={**sent, "version": "1.0"})
    assert first.status_code == 200, first.text
    got = first.json()
    assert (got["owner"], got["name"], got["version"]) == ("ada", "gliner", "1.0")
    assert got["task_types"] == ["ner", "classification"]  # each once
    assert (got["modalities"], got["languages"], got["max_batch"]) == (["text"], ["fr", "en"], 32)
    assert got["params"][0] == {
        "name": "threshold", "type": "number", "default": 0.5, "min": 0.0, "max": 1.0, "choices": [], "description": ""
    }  # fmt: skip
    assert got["online"] is True and got["left"] is False and got["shared"] is False
    again = await client.put(url(), json={**sent, "version": "1.0"})
    assert again.json()["registered_at"] == got["registered_at"]
    assert len((await client.get("/api/preannotators")).json()) == 1
    changed = await client.put(url(), json={**NER, "version": "1.1", "max_batch": 8})
    assert (changed.json()["version"], changed.json()["max_batch"], changed.json()["params"]) == ("1.1", 8, [])
    assert (await client.get(url())).json()["version"] == "1.1"


async def test_what_it_says_is_checked(client, login) -> None:
    login("u1", "ada")
    for bad in (
        {"task_types": []},
        {"task_types": ["ner", "nothing"]},
        {"modalities": ["smell"]},
        {"max_batch": 0},
        {"max_batch": 5000},
        {"params": [{"name": "Bad Name", "type": "string"}]},
        {"params": [{"name": "a", "type": "number", "default": "x"}]},
        {"params": [{"name": "a", "type": "integer", "default": 1.5}]},
        {"params": [{"name": "a", "type": "number", "default": 5, "min": 0, "max": 1}]},
        {"params": [{"name": "a", "type": "number", "min": 2, "max": 1}]},
        {"params": [{"name": "a", "type": "choice"}]},
        {"params": [{"name": "a", "type": "choice", "choices": ["x"], "default": "y"}]},
        {"params": [{"name": "a", "type": "string", "choices": ["x"]}]},
        {"params": [{"name": "a", "type": "string", "min": 1}]},
        {"params": [{"name": "a", "type": "string"}, {"name": "a", "type": "string"}]},
        {"surprise": 1},
    ):
        response = await register(client, **bad)
        assert response.status_code == 422, (bad, response.text)
    assert (await register(client, "Not A Name")).status_code == 422
    assert "Known:" in (await register(client, task_types=["nothing"])).json()["detail"]
    assert (await client.get("/api/preannotators")).json() == []


async def test_it_is_online_while_it_beats_and_offline_a_little_after(client, login, db) -> None:
    login("u1", "ada")
    await register(client)
    await db.execute(update(Preannotator).values(last_seen_at=datetime.now(UTC) - timedelta(minutes=10)))
    await db.commit()
    stale = (await client.get(url())).json()
    assert stale["online"] is False and stale["left"] is False
    assert [p["name"] for p in (await client.get("/api/preannotators")).json()] == ["gliner"]  # still listed
    assert (await client.get("/api/preannotators?online=true")).json() == []
    assert len((await client.get("/api/preannotators?online=false")).json()) == 1
    beat = await client.post(url(what="/heartbeat"))
    assert beat.status_code == 200 and beat.json()["online"] is True
    assert len((await client.get("/api/preannotators?online=true")).json()) == 1


async def test_it_leaves_and_comes_back_by_registering_again(client, login) -> None:
    login("u1", "ada")
    await register(client)
    assert (await client.delete(url())).status_code == 204
    assert (await client.delete(url())).status_code == 204  # again: nothing changes
    gone = (await client.get(url())).json()
    assert gone["left"] is True and gone["online"] is False
    assert (await client.post(url(what="/heartbeat"))).status_code == 409  # it left: register again
    back = await register(client)
    assert back.json()["left"] is False and back.json()["online"] is True


async def test_only_its_owner_registers_and_sees_it(client, login) -> None:
    login("u1", "ada")
    await register(client)
    login("u2", "bob")
    assert (await register(client, owner="ada")).status_code == 403
    assert (await client.get(url())).status_code == 404  # for others it does not exist
    assert (await client.post(url(what="/heartbeat"))).status_code == 404
    assert (await client.delete(url())).status_code == 404
    assert (await client.get("/api/preannotators")).json() == []
    assert (await register(client, owner="bob")).status_code == 200  # the same name, as his own
    assert [p["owner"] for p in (await client.get("/api/preannotators")).json()] == ["bob"]


async def test_the_ones_that_can_work_on_a_task_are_found_by_type_and_dataset(client, ready, db, login) -> None:
    await register(client, "gliner", shared=True, modalities=["text"])
    await register(client, "tabby", task_types=["row_label"])
    await register(client, "viewer", task_types=["ner"], modalities=["image"])
    assert [p["name"] for p in (await client.get("/api/preannotators?task_type=ner")).json()] == ["gliner", "viewer"]
    on_data = (await client.get(f"/api/preannotators?task_type=ner&dataset={DATASET}")).json()
    assert [p["name"] for p in on_data] == ["gliner"]  # `viewer` reads images only; the dataset is text
    assert (await client.get("/api/preannotators?dataset=ada/nothing")).status_code == 404
    # somebody who can edit the dataset also finds what others share, and nothing else of theirs
    await share(db, DATASET, "u2", "maintainer")
    login("u2", "bob")
    await register(client, "mine", owner="bob", task_types=["ner"])
    mine = (await client.get(f"/api/preannotators?task_type=ner&dataset={DATASET}")).json()
    assert [(p["owner"], p["name"]) for p in mine] == [("ada", "gliner"), ("bob", "mine")]
    assert [p["name"] for p in (await client.get("/api/preannotators")).json()] == ["mine"]
    # somebody who cannot edit it is refused
    await share(db, DATASET, "u3", "annotator")
    login("u3", "eve")
    assert (await client.get(f"/api/preannotators?dataset={DATASET}")).status_code == 403


async def test_a_person_has_a_limited_number(client, login, monkeypatch) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "PREANNOTATORS_MAX", 2)
    login("u1", "ada")
    assert (await register(client, "a")).status_code == 200
    assert (await register(client, "b")).status_code == 200
    assert (await register(client, "c")).status_code == 409
    assert (await register(client, "a", version="2")).status_code == 200  # one that exists is still changed
