from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.config import settings
from app.models import Annotation, PreannotationItem, PreannotationRun, Preannotator, Proposal
from tests.routers.test_annotations import answer_url, label, make
from tests.routers.test_dataset_files import work as work
from tests.routers.test_preannotations import ready as ready
from tests.routers.test_preannotators import NER, register, url

WORKER = {"X-Api-Key": "worker-key-of-sixteen-characters"}

__all__ = ["ready", "work"]  # the dataset: 5 rows in train, 2 in test


async def give(client, task: dict, **changes):
    body = {"preannotator": "ada/gliner", **changes}
    return await client.post(f"/api/tasks/{task['id']}/preannotations", json=body)


async def claim(client, limit: int | None = None, name: str = "gliner") -> dict:
    response = await client.post(url(name, "ada", "/claim"), json={"limit": limit} if limit else {})
    assert response.status_code == 200, response.text
    return response.json()


def proposal(row: int, label_id: str, split: str = "train") -> dict:
    return {"split": split, "row_index": row, "payload": {"label_id": label_id}, "confidence": 0.8}


async def send(client, lease: str, proposals: list[dict] | None = None, failures: list[dict] | None = None):
    body = {"lease": lease, "proposals": proposals or [], "failures": failures or []}
    return await client.post(url("gliner", "ada", "/results"), json=body)


async def started(client, **changes):
    await register(client)
    task = await make(client)
    response = await give(client, task, **changes)
    assert response.status_code == 201, response.text
    return task, response.json()


async def test_a_run_given_to_a_preannotator_is_queued_with_its_rows_and_they_are_taken_in_order(client, ready) -> None:
    task, run = await started(client)
    assert (run["status"], run["expected"]) == ("queued", 7)
    assert run["preannotator"] == "ada/gliner" and run["queue"] == {"todo": 7, "leased": 0, "done": 0, "failed": 0}
    first = await claim(client, 3)
    assert first["run_id"] == run["id"] and first["task"]["type"] == "classification"
    assert [i["ref"] for i in first["items"]] == ["test:0", "test:1", "train:0"]
    assert first["items"][0]["text"] == "nice" and {x["name"] for x in first["labels"]} == {"pos", "neg"}
    second = await claim(client, 10)
    assert [i["ref"] for i in second["items"]][:2] == ["train:1", "train:2"] and len(second["items"]) == 4
    assert second["lease"] != first["lease"]
    nothing = await claim(client)
    assert nothing["lease"] is None and nothing["items"] == []


async def test_the_results_make_proposals_and_the_run_is_done_when_nothing_is_left(client, ready, db) -> None:
    task, run = await started(client, selection={"mode": "sample", "size": 2, "seed": 1})
    assert run["expected"] == 2
    pos = label(task, "pos")
    batch = await claim(client)
    assert len(batch["items"]) == 2
    first, second = batch["items"]
    sent = await send(
        client,
        batch["lease"],
        [proposal(first["row_index"], pos, first["split"])],
        [{"split": second["split"], "row_index": second["row_index"], "message": "too long"}],
    )
    assert sent.status_code == 200, sent.text
    assert (sent.json()["kept"], sent.json()["failed"], sent.json()["run_status"]) == (1, 1, "done")
    assert len((await db.scalars(select(Proposal))).all()) == 1
    assert (await db.scalars(select(Annotation))).all() == []  # a proposal is never an answer
    again = await send(client, batch["lease"], [proposal(first["row_index"], pos, first["split"])])
    assert again.status_code == 200 and again.json()["kept"] == 0  # the same results twice change nothing
    assert (await claim(client))["lease"] is None


async def test_a_proposal_that_is_not_valid_fails_its_row_and_the_others_are_kept(client, ready) -> None:
    task, _ = await started(client)
    pos = label(task, "pos")
    batch = await claim(client, 2)
    good, wrong = batch["items"]
    bad = {
        **proposal(wrong["row_index"], pos, wrong["split"]),
        "payload": {"label_id": "0" * 8 + "-0000-0000-0000-" + "0" * 12},
    }
    sent = (await send(client, batch["lease"], [proposal(good["row_index"], pos, good["split"]), bad])).json()
    assert sent["kept"] == 1 and len(sent["rejected"]) == 1 and sent["rejected"][0]["index"] == 1
    assert sent["failed"] == 0  # told by it; the refused one is failed all the same
    queue = (await client.get(f"/api/tasks/{task['id']}/preannotations")).json()[0]["queue"]
    assert (queue["done"], queue["failed"], queue["leased"]) == (1, 1, 0)


async def test_a_row_that_is_not_in_the_lease_is_not_done_and_a_lease_that_is_unknown_is_refused(client, ready) -> None:
    task, _ = await started(client)
    pos = label(task, "pos")
    batch = await claim(client, 2)
    other = (await send(client, batch["lease"], [proposal(4, pos, "train")])).json()
    assert other["kept"] == 0 and len(other["rejected"]) == 1
    unknown = await send(client, "00000000-0000-0000-0000-000000000000", [proposal(0, pos)])
    assert unknown.status_code == 409


async def test_a_lease_that_ended_gives_its_rows_to_the_next_claim_and_a_row_has_a_few_tries(client, ready, db) -> None:
    task, run = await started(client, selection={"mode": "sample", "size": 1, "seed": 3})
    pos = label(task, "pos")
    for _ in range(3):  # the tries
        batch = await claim(client)
        assert len(batch["items"]) == 1
        await db.execute(update(PreannotationItem).values(lease_until=datetime.now(UTC) - timedelta(seconds=1)))
        await db.commit()
    last = await claim(client)
    assert last["lease"] is None  # three tries and nothing: the row is failed
    item = (await db.scalars(select(PreannotationItem))).one()
    assert item.status == "failed" and item.tries == 3
    late = await send(
        client, batch["lease"], [proposal(batch["items"][0]["row_index"], pos, batch["items"][0]["split"])]
    )
    assert late.status_code == 200 and late.json()["kept"] == 0  # nothing left to do under it
    got = (await client.get(f"/api/tasks/{task['id']}/preannotations")).json()
    assert got[0]["id"] == run["id"] and got[0]["status"] == "failed" and got[0]["queue"]["failed"] == 1


async def test_a_lease_that_ended_may_still_send_when_nobody_took_the_rows_since(client, ready, db) -> None:
    task, _ = await started(client, selection={"mode": "sample", "size": 1, "seed": 3})
    batch = await claim(client)
    await db.execute(update(PreannotationItem).values(lease_until=datetime.now(UTC) - timedelta(seconds=1)))
    await db.commit()
    row = batch["items"][0]["row_index"]
    sent = await send(client, batch["lease"], [proposal(row, label(task, "pos"))])
    assert sent.status_code == 409 or sent.json()["kept"] == 1


async def test_one_run_at_a_time_and_stopping_and_resuming(client, ready) -> None:
    task, run = await started(client)
    assert (await give(client, task)).status_code == 409
    stopped = await client.patch(f"/api/preannotations/{run['id']}", json={"status": "stopped"})
    assert stopped.status_code == 200 and stopped.json()["status"] == "stopped"
    assert (await claim(client))["lease"] is None
    resumed = await client.patch(f"/api/preannotations/{run['id']}", json={"status": "running"})
    assert resumed.status_code == 200
    assert len((await claim(client, 2))["items"]) == 2
    batch = await claim(client, 1)
    await client.patch(f"/api/preannotations/{run['id']}", json={"status": "stopped"})
    refused = await send(client, batch["lease"], [proposal(2, label(task, "pos"))])
    assert refused.status_code == 409


async def test_what_a_run_is_given_is_checked(client, ready, db) -> None:
    await register(client)
    task = await make(client)
    pos = label(task, "pos")
    both = await client.post(
        f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/gliner", "model": "x"}
    )
    assert both.status_code == 422
    neither = await client.post(f"/api/tasks/{task['id']}/preannotations", json={})
    assert neither.status_code == 422
    assert (await give(client, task, preannotator="ada/nobody")).status_code == 404
    assert (await give(client, task, params={"unknown": 1})).status_code == 422
    assert (await give(client, task, selection={"mode": "sample"})).status_code == 422  # a sample has a size
    await register(client, "tagger", task_types=["ner"])
    assert (await give(client, task, preannotator="ada/tagger")).status_code == 422
    await client.put(url(), json={**NER, "version": "1.0"})
    await db.execute(update(Preannotator).values(last_seen_at=datetime.now(UTC) - timedelta(hours=1)))
    await db.commit()
    assert (await give(client, task)).status_code == 409  # not online
    # a push run cannot be sent to by the user when the run is given to a preannotator
    await client.put(url(), json={**NER, "version": "1.0"})
    run = (await give(client, task)).json()
    pushed = await client.post(f"/api/preannotations/{run['id']}/proposals", json={"items": [proposal(0, pos)]})
    assert pushed.status_code in (409, 422)


async def test_unannotated_rows_only_and_all_rows(client, ready) -> None:
    await register(client)
    task = await make(client)
    pos = label(task, "pos")
    done = await client.put(answer_url(task, row=0), json={"label_id": pos, "status": "submitted"})
    assert done.status_code == 200, done.text
    run = (await give(client, task)).json()
    assert run["expected"] == 6
    await client.patch(f"/api/preannotations/{run['id']}", json={"status": "stopped"})
    every = await give(client, task, selection={"mode": "all"})
    assert every.status_code == 201 and every.json()["expected"] == 7


async def test_only_the_owner_claims_and_sends(client, ready, login) -> None:
    await started(client)
    login("u2", "bob")
    assert (await client.post(url("gliner", "ada", "/claim"), json={})).status_code in (403, 404)
    assert (await send(client, "00000000-0000-0000-0000-000000000000")).status_code in (403, 404)


async def test_the_sweep_gives_up_the_run_of_a_preannotator_that_is_gone(client, ready, db, monkeypatch) -> None:
    monkeypatch.setattr(settings, "WORKER_API_KEY", WORKER["X-Api-Key"])
    _, run = await started(client)
    old = datetime.now(UTC) - timedelta(seconds=settings.PREANNOTATION_ABANDON_AFTER_SECONDS + 60)
    await db.execute(update(Preannotator).values(last_seen_at=old))
    await db.commit()
    swept = await client.post("/api/internal/dataset-uploads/expire", headers=WORKER)
    assert swept.status_code == 200, swept.text
    state = await db.scalar(select(PreannotationRun.status).where(PreannotationRun.id == run["id"]))
    assert state == "failed"


async def test_the_rows_that_failed_are_told_with_why_and_a_run_says_whether_its_preannotator_is_there(
    client, ready, db, login
) -> None:
    _, run = await started(client, selection={"mode": "sample", "size": 2, "seed": 1})
    assert run["preannotator_online"] is True
    batch = await claim(client)
    first, second = batch["items"]
    await send(
        client,
        batch["lease"],
        [],
        [
            {"split": first["split"], "row_index": first["row_index"], "message": "too long"},
            {"split": second["split"], "row_index": second["row_index"], "message": "no idea"},
        ],
    )
    failed = (await client.get(f"/api/preannotations/{run['id']}/failures")).json()
    assert sorted(f["message"] for f in failed) == ["no idea", "too long"]
    assert {(f["split"], f["row_index"]) for f in failed} == {(i["split"], i["row_index"]) for i in batch["items"]}
    login("u2", "bob")
    assert (await client.get(f"/api/preannotations/{run['id']}/failures")).status_code in (403, 404)
    login("u1", "ada")
    await db.execute(update(Preannotator).values(last_seen_at=datetime.now(UTC) - timedelta(hours=1)))
    await db.commit()
    assert (await client.get(f"/api/preannotations/{run['id']}")).json()["preannotator_online"] is False
