from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.models import Trainer
from tests.routers.test_annotations import DATASET, ready
from tests.routers.test_dataset_files import work
from tests.routers.test_datasets import share

__all__ = ["ready", "work"]

CLASSIFIER = {"task_types": ["classification", "ner"], "version": "1.0"}


def url(name: str = "tfidf", owner: str = "ada", what: str = "") -> str:
    return f"/api/trainers/{owner}/{name}{what}"


async def register(client, name: str = "tfidf", owner: str = "ada", **changes):
    return await client.put(url(name, owner), json={**CLASSIFIER, **changes})


async def test_a_trainer_says_what_it_can_train_and_the_same_call_twice_changes_nothing(client, login) -> None:
    login("u1", "ada")
    sent = {
        "task_types": ["classification", "ner", "classification"],
        "modalities": ["text"],
        "languages": ["FR", "en"],
        "hardware": {"kind": "gpu", "memory_gb": 64, "gpus": 2, "gpu_memory_gb": 24},
        "max_jobs": 2,
        "max_rows": 500_000,
        "description": "A fine-tuned encoder",
        "params": [
            {"name": "learning_rate", "type": "number", "default": 0.001, "min": 0, "max": 1},
            {"name": "epochs", "type": "integer", "default": 3, "min": 1, "max": 100},
        ],
    }
    first = await client.put(url(), json={**sent, "version": "1.0"})
    assert first.status_code == 200, first.text
    got = first.json()
    assert (got["owner"], got["name"], got["version"]) == ("ada", "tfidf", "1.0")
    assert got["task_types"] == ["classification", "ner"]  # each once
    assert (got["modalities"], got["languages"]) == (["text"], ["fr", "en"])
    assert got["hardware"] == {"kind": "gpu", "memory_gb": 64.0, "gpus": 2, "gpu_memory_gb": 24.0}
    assert (got["max_jobs"], got["max_rows"]) == (2, 500_000)
    assert [p["name"] for p in got["params"]] == ["learning_rate", "epochs"]
    assert got["online"] is True and got["left"] is False and got["shared"] is False
    again = await client.put(url(), json={**sent, "version": "1.0"})
    assert again.json()["registered_at"] == got["registered_at"]
    assert len((await client.get("/api/trainers")).json()) == 1
    changed = await client.put(url(), json={**CLASSIFIER, "version": "1.1"})
    assert (changed.json()["version"], changed.json()["params"]) == ("1.1", [])
    assert changed.json()["hardware"]["kind"] == "cpu" and changed.json()["max_rows"] is None
    assert (await client.get(url())).json()["version"] == "1.1"


async def test_what_it_says_is_checked(client, login) -> None:
    login("u1", "ada")
    for bad in (
        {"task_types": []},
        {"task_types": ["ner", "nothing"]},
        {"modalities": ["smell"]},
        {"max_jobs": 0},
        {"max_jobs": 1000},
        {"max_rows": 0},
        {"hardware": {"kind": "tpu"}},
        {"hardware": {"kind": "cpu", "gpus": 1}},
        {"hardware": {"kind": "gpu"}},
        {"hardware": {"kind": "gpu", "gpus": 1, "gpu_memory_gb": -1}},
        {"hardware": {"kind": "cpu", "memory_gb": 0}},
        {"params": [{"name": "Bad Name", "type": "string"}]},
        {"params": [{"name": "a", "type": "number", "default": 5, "min": 0, "max": 1}]},
        {"params": [{"name": "a", "type": "string"}, {"name": "a", "type": "string"}]},
        {"surprise": 1},
    ):
        response = await register(client, **bad)
        assert response.status_code == 422, (bad, response.text)
    assert (await register(client, "Not A Name")).status_code == 422
    assert "Known:" in (await register(client, task_types=["nothing"])).json()["detail"]
    assert (await client.get("/api/trainers")).json() == []


async def test_it_is_online_while_it_beats_and_offline_a_little_after(client, login, db) -> None:
    login("u1", "ada")
    await register(client)
    await db.execute(update(Trainer).values(last_seen_at=datetime.now(UTC) - timedelta(minutes=10)))
    await db.commit()
    stale = (await client.get(url())).json()
    assert stale["online"] is False and stale["left"] is False
    assert [t["name"] for t in (await client.get("/api/trainers")).json()] == ["tfidf"]  # still listed
    assert (await client.get("/api/trainers?online=true")).json() == []
    assert len((await client.get("/api/trainers?online=false")).json()) == 1
    beat = await client.post(url(what="/heartbeat"))
    assert beat.status_code == 200 and beat.json()["online"] is True
    assert len((await client.get("/api/trainers?online=true")).json()) == 1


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
    assert (await client.get("/api/trainers")).json() == []
    assert (await register(client, owner="bob")).status_code == 200  # the same name, as his own
    assert [t["owner"] for t in (await client.get("/api/trainers")).json()] == ["bob"]


async def test_a_trainer_and_a_preannotator_of_the_same_name_do_not_meet(client, login) -> None:
    login("u1", "ada")
    await register(client, "both")
    assert (await client.put("/api/preannotators/ada/both", json=CLASSIFIER)).status_code == 200
    assert (await client.delete(url("both"))).status_code == 204
    assert (await client.get("/api/preannotators/ada/both")).json()["left"] is False
    assert [t["name"] for t in (await client.get("/api/trainers")).json()] == ["both"]


async def test_the_ones_that_can_train_on_a_task_are_found_by_type_and_dataset(client, ready, db, login) -> None:
    await register(client, "tfidf", shared=True, modalities=["text"])
    await register(client, "tabby", task_types=["row_label"])
    await register(client, "viewer", task_types=["ner"], modalities=["image"])
    assert [t["name"] for t in (await client.get("/api/trainers?task_type=ner")).json()] == ["tfidf", "viewer"]
    on_data = (await client.get(f"/api/trainers?task_type=ner&dataset={DATASET}")).json()
    assert [t["name"] for t in on_data] == ["tfidf"]  # `viewer` reads images only; the dataset is text
    assert (await client.get("/api/trainers?dataset=ada/nothing")).status_code == 404
    # somebody who can edit the dataset also finds what others share, and nothing else of theirs
    await share(db, DATASET, "u2", "maintainer")
    login("u2", "bob")
    await register(client, "mine", owner="bob", task_types=["ner"])
    mine = (await client.get(f"/api/trainers?task_type=ner&dataset={DATASET}")).json()
    assert [(t["owner"], t["name"]) for t in mine] == [("ada", "tfidf"), ("bob", "mine")]
    assert [t["name"] for t in (await client.get("/api/trainers")).json()] == ["mine"]
    # somebody who cannot edit it is refused
    await share(db, DATASET, "u3", "annotator")
    login("u3", "eve")
    assert (await client.get(f"/api/trainers?dataset={DATASET}")).status_code == 403


async def test_a_person_has_a_limited_number(client, login, monkeypatch) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "TRAINERS_MAX", 2)
    login("u1", "ada")
    assert (await register(client, "a")).status_code == 200
    assert (await register(client, "b")).status_code == 200
    assert (await register(client, "c")).status_code == 409
    assert (await register(client, "a", version="2")).status_code == 200  # one that exists is still changed
