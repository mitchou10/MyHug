import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Annotation, Proposal, ProposalDecision
from tests.routers.test_annotations import DATASET, answer_url, label, make
from tests.routers.test_dataset_files import TEST, TRAIN, part, push
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_datasets import create as create_dataset
from tests.routers.test_datasets import share


@pytest.fixture
async def ready(client: httpx2.AsyncClient, login, work) -> None:
    """A dataset of ada's with a train and a test split, read by the worker."""
    login("u1", "ada")
    await create_dataset(client, visibility="private")
    await push(client, part("train.csv", TRAIN), part("test.csv", TEST), address=f"/api/datasets/{DATASET}")
    await work()


async def start(client: httpx2.AsyncClient, task: dict, **changes) -> dict:
    body = {"model": "acme/sentiment", "version": "v1", **changes}
    response = await client.post(f"/api/tasks/{task['id']}/preannotations", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def item(row: int, label_id: str, split: str = "train", confidence: float | None = 0.9) -> dict:
    return {"split": split, "row_index": row, "payload": {"label_id": label_id}, "confidence": confidence}


async def propose(client: httpx2.AsyncClient, run: dict, *items: dict) -> dict:
    response = await client.post(f"/api/preannotations/{run['id']}/proposals", json={"items": list(items)})
    assert response.status_code == 200, response.text
    return response.json()


async def rows(client: httpx2.AsyncClient, task: dict) -> list[dict]:
    return (await client.get(f"/api/tasks/{task['id']}/rows?split=train")).json()["rows"]


@pytest.fixture
async def proposed(client, ready):
    """A task, a run of a model, and its proposals for rows 0 (pos) and 1 (neg)."""
    task = await make(client)
    run = await start(client, task)
    pos, neg = label(task, "pos"), label(task, "neg")
    await propose(client, run, item(0, pos), item(1, neg, confidence=0.4))
    return task, run, pos, neg


# ---- runs and batches


async def test_a_run_names_its_model_and_takes_proposals_in_batches(client, ready) -> None:
    task = await make(client)
    run = await start(client, task, expected=3, params={"threshold": 0.5})
    assert (run["status"], run["model"], run["version"], run["expected"]) == ("running", "acme/sentiment", "v1", 3)
    assert run["params"] == {"threshold": 0.5} and run["can_edit"] and run["proposals"] == 0
    pos = label(task, "pos")
    assert await propose(client, run, item(0, pos), item(1, pos)) == {
        "created": 2,
        "replaced": 0,
        "skipped": 0,
        "rejected": [],
    }
    # The same batch again changes nothing.
    assert (await propose(client, run, item(0, pos), item(1, pos)))["replaced"] == 2
    assert (await client.get(f"/api/preannotations/{run['id']}")).json()["proposals"] == 2
    assert [r["id"] for r in (await client.get(f"/api/tasks/{task['id']}/preannotations")).json()] == [run["id"]]


async def test_a_proposal_that_is_not_valid_is_told_and_the_others_are_kept(client, ready) -> None:
    task = await make(client)
    run = await start(client, task)
    pos = label(task, "pos")
    ghost = "00000000-0000-0000-0000-000000000000"
    result = await propose(
        client,
        run,
        item(0, pos),
        item(0, pos),  # twice in the batch
        item(99, pos),  # no such row
        item(1, ghost),  # no such label
        item(2, pos, split="nope"),
        {"split": "train", "row_index": 3, "payload": {"value": 1}},  # not the answer of this task
    )
    assert (result["created"], [r["index"] for r in result["rejected"]]) == (1, [1, 2, 3, 4, 5])


async def test_a_batch_has_at_most_two_thousand_proposals(client, ready) -> None:
    task = await make(client)
    run = await start(client, task)
    big = [item(0, label(task, "pos"))] * 2001
    response = await client.post(f"/api/preannotations/{run['id']}/proposals", json={"items": big})
    assert response.status_code == 422


async def test_a_proposal_is_not_an_answer(client, proposed, db: AsyncSession) -> None:
    task, _, pos, _ = proposed
    first = (await rows(client, task))[0]
    assert first["mine"] is None and first["proposal"]["payload"]["label_id"] == pos
    assert first["proposal"]["confidence"] == 0.9
    progress = (await client.get(f"/api/tasks/{task['id']}/progress")).json()
    assert (progress["mine"], progress["answered_rows"], progress["by_label"]) == (0, 0, [])
    assert (await db.execute(select(func.count()).select_from(Annotation))).scalar_one() == 0


async def test_a_run_that_is_stopped_takes_nothing_until_it_resumes(client, proposed) -> None:
    task, run, pos, _ = proposed
    stopped = await client.patch(f"/api/preannotations/{run['id']}", json={"status": "stopped"})
    assert stopped.json()["status"] == "stopped"
    refused = await client.post(f"/api/preannotations/{run['id']}/proposals", json={"items": [item(2, pos)]})
    assert refused.status_code == 409
    await client.patch(f"/api/preannotations/{run['id']}", json={"status": "running"})
    assert (await propose(client, run, item(2, pos)))["created"] == 1
    done = await client.patch(f"/api/preannotations/{run['id']}", json={"status": "done"})
    assert done.json()["status"] == "done"


async def test_the_last_run_to_speak_is_the_one_shown(client, proposed) -> None:
    task, _, pos, neg = proposed
    second = await start(client, task, version="v2")
    await propose(client, second, item(0, neg))
    first = (await rows(client, task))[0]
    assert first["proposal"]["payload"]["label_id"] == neg and first["proposal"]["run_id"] == second["id"]


# ---- deciding


async def test_accepting_makes_the_answer_and_the_decision_and_it_cannot_be_decided_twice(
    client, proposed, db: AsyncSession
) -> None:
    task, run, pos, _ = proposed
    proposal = (await rows(client, task))[0]["proposal"]
    accepted = await client.post(f"/api/proposals/{proposal['id']}/accept", json={"decision_ms": 1200})
    assert accepted.status_code == 200, accepted.text
    mine = accepted.json()
    assert (mine["label_id"], mine["origin"], mine["status"], mine["proposal_id"]) == (
        pos,
        "model_accepted",
        "submitted",
        proposal["id"],
    )
    first = (await rows(client, task))[0]
    assert first["mine"]["origin"] == "model_accepted" and first["proposal"] is None
    decision = (await db.execute(select(ProposalDecision))).scalar_one()
    assert (decision.outcome, decision.edit_score, decision.decision_ms, decision.confidence) == (
        "accepted",
        0,
        1200,
        0.9,
    )
    assert (decision.model, decision.version, decision.task_type, decision.modality) == (
        "acme/sentiment",
        "v1",
        "classification",
        "text",
    )
    assert (await client.post(f"/api/proposals/{proposal['id']}/accept", json={})).status_code == 409
    assert (await client.get(f"/api/preannotations/{run['id']}")).json()["accepted"] == 1


async def test_the_server_decides_whether_a_proposal_was_corrected(client, proposed, db: AsyncSession) -> None:
    task, _, pos, neg = proposed
    rows_ = await rows(client, task)
    # A person who answers the same as the proposal: kept as it was, whatever the screen thinks.
    kept = await client.put(
        answer_url(task, row=0),
        json={"label_id": pos, "reason": "clear", "proposal_id": rows_[0]["proposal"]["id"]},
    )
    assert kept.json()["origin"] == "model_accepted"
    # A person who answers otherwise: corrected.
    changed = await client.put(
        answer_url(task, row=1), json={"label_id": pos, "proposal_id": rows_[1]["proposal"]["id"]}
    )
    assert changed.json()["origin"] == "model_edited"
    outcomes = {d.outcome: d.edit_score for d in (await db.execute(select(ProposalDecision))).scalars()}
    assert outcomes == {"accepted": 0, "edited": 1}


async def test_a_draft_decides_nothing_until_it_is_submitted(client, proposed, db: AsyncSession) -> None:
    task, _, pos, neg = proposed
    proposal = (await rows(client, task))[0]["proposal"]
    draft = await client.put(
        answer_url(task, row=0), json={"label_id": neg, "status": "draft", "proposal_id": proposal["id"]}
    )
    assert (draft.json()["origin"], draft.json()["status"]) == ("model_edited", "draft")
    assert (await db.execute(select(func.count()).select_from(ProposalDecision))).scalar_one() == 0
    await client.put(answer_url(task, row=0), json={"label_id": pos, "proposal_id": proposal["id"]})
    assert (await db.execute(select(ProposalDecision.outcome))).scalar_one() == "accepted"


async def test_an_answer_that_changes_later_keeps_its_decision_and_follows_its_origin(client, proposed, db) -> None:
    task, _, pos, neg = proposed
    proposal = (await rows(client, task))[0]["proposal"]
    await client.put(answer_url(task, row=0), json={"label_id": pos, "proposal_id": proposal["id"]})
    later = await client.put(answer_url(task, row=0), json={"label_id": neg})  # no proposal_id this time
    assert later.json()["origin"] == "model_edited" and later.json()["proposal_id"] == proposal["id"]
    assert (await db.execute(select(ProposalDecision.outcome))).scalar_one() == "accepted"  # immutable
    again = await client.put(answer_url(task, row=0), json={"label_id": neg, "proposal_id": proposal["id"]})
    assert again.status_code == 409


async def test_a_proposal_is_about_its_own_row(client, proposed) -> None:
    task, _, pos, _ = proposed
    proposal = (await rows(client, task))[0]["proposal"]
    elsewhere = await client.put(answer_url(task, row=2), json={"label_id": pos, "proposal_id": proposal["id"]})
    assert elsewhere.status_code == 404


async def test_a_rejection_is_mine_alone_and_counts_against_the_model(client, proposed, db, login) -> None:
    task, run, pos, _ = proposed
    await share(db, DATASET, "u2", "annotator")
    proposal = (await rows(client, task))[0]["proposal"]
    rejected = await client.post(f"/api/proposals/{proposal['id']}/reject", json={"decision_ms": 800})
    assert rejected.json() == {"proposal_id": proposal["id"], "outcome": "rejected"}
    assert (await rows(client, task))[0]["proposal"] is None and (await rows(client, task))[0]["mine"] is None
    assert (await client.post(f"/api/proposals/{proposal['id']}/reject", json={})).status_code == 409
    login("u2", "bob")  # for somebody else, the proposal is still there
    assert (await rows(client, task))[0]["proposal"]["id"] == proposal["id"]
    stats = (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()
    assert stats["mine_only"] and stats["models"] == []  # bob decided nothing: ada's rejection is not his to see


async def test_an_extraction_is_checked_against_the_text_when_it_is_validated(client, ready) -> None:
    task = await make(client, name="ents", type="ner", labels=[{"name": "word"}])
    run = await start(client, task)
    word = label(task, "word")
    spans = lambda end: {"spans": [{"start": 0, "end": end, "label_id": word}]}  # noqa: E731
    await propose(
        client,
        run,
        {"split": "train", "row_index": 0, "payload": spans(5)},  # "great"
        {"split": "train", "row_index": 1, "payload": spans(500)},  # beyond the text
    )
    rows_ = await rows(client, task)
    good = await client.post(f"/api/proposals/{rows_[0]['proposal']['id']}/accept", json={})
    assert good.status_code == 200 and good.json()["spans"][0]["text"] == "great"
    bad = await client.post(f"/api/proposals/{rows_[1]['proposal']['id']}/accept", json={})
    assert bad.status_code == 422


async def test_a_regression_is_corrected_by_how_far_it_was(client, ready, db) -> None:
    task = await make(
        client, name="score", type="regression", text_column=None, scale={"min": 0, "max": 10, "step": 1}, labels=[]
    )
    run = await start(client, task)
    await propose(client, run, {"split": "train", "row_index": 0, "payload": {"value": 4}})
    proposal = (await rows(client, task))[0]["proposal"]
    assert proposal["payload"]["value"] == 4
    await client.put(answer_url(task, row=0), json={"value": 6, "proposal_id": proposal["id"]})
    decision = (await db.execute(select(ProposalDecision))).scalar_one()
    assert (decision.outcome, decision.edit_score) == ("edited", pytest.approx(0.2))


# ---- statistics


async def test_the_statistics_are_by_version_of_a_model(client, proposed, ready) -> None:
    task, _, pos, neg = proposed
    second = await start(client, task, version="v2")
    await propose(client, second, item(2, pos), item(3, neg))
    rows_ = await rows(client, task)
    await client.put(answer_url(task, row=0), json={"label_id": pos, "proposal_id": rows_[0]["proposal"]["id"]})
    await client.put(answer_url(task, row=1), json={"label_id": pos, "proposal_id": rows_[1]["proposal"]["id"]})
    await client.post(f"/api/proposals/{rows_[2]['proposal']['id']}/reject", json={"decision_ms": 100})
    stats = (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()
    assert stats["mine_only"] is False
    v1, v2 = stats["models"]
    assert (v1["version"], v1["decided"], v1["accepted"], v1["edited"], v1["rejected"]) == ("v1", 2, 1, 1, 0)
    assert (v1["score"], v1["accept_rate"], v1["edit_rate"], v1["mean_edit_score"]) == (0.75, 0.5, 0.5, 1)
    assert (v2["version"], v2["decided"], v2["rejected"], v2["mean_decision_ms"]) == ("v2", 1, 1, 100)
    assert v2["mean_edit_score"] is None


async def test_an_annotator_sees_only_their_own_decisions(client, proposed, db, login) -> None:
    task, _, pos, _ = proposed
    await share(db, DATASET, "u2", "annotator")
    rows_ = await rows(client, task)
    await client.put(answer_url(task, row=0), json={"label_id": pos, "proposal_id": rows_[0]["proposal"]["id"]})
    login("u2", "bob")
    mine = (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()
    assert mine["mine_only"] and mine["models"] == []
    await client.put(answer_url(task, row=1), json={"label_id": pos, "proposal_id": rows_[1]["proposal"]["id"]})
    assert (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()["models"][0]["decided"] == 1
    login("u1", "ada")
    assert (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()["models"][0]["decided"] == 2


async def test_a_deleted_run_takes_its_proposals_but_not_the_answers_or_the_statistics(
    client, proposed, db: AsyncSession
) -> None:
    task, run, pos, _ = proposed
    rows_ = await rows(client, task)
    await client.put(answer_url(task, row=0), json={"label_id": pos, "proposal_id": rows_[0]["proposal"]["id"]})
    assert (await client.delete(f"/api/preannotations/{run['id']}")).status_code == 204
    assert (await client.get(f"/api/preannotations/{run['id']}")).status_code == 404
    assert (await client.get(f"/api/tasks/{task['id']}/preannotations")).json() == []
    assert (await db.execute(select(func.count()).select_from(Proposal))).scalar_one() == 0
    after = await rows(client, task)
    assert after[0]["mine"]["origin"] == "model_accepted" and after[0]["mine"]["proposal_id"] is None
    assert after[1]["proposal"] is None
    stats = (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()
    assert stats["models"][0]["decided"] == 1


async def test_a_row_somebody_decided_on_is_not_changed_by_a_second_batch(client, proposed) -> None:
    task, run, pos, neg = proposed
    proposal = (await rows(client, task))[0]["proposal"]
    await client.post(f"/api/proposals/{proposal['id']}/accept", json={})
    result = await propose(client, run, item(0, neg), item(1, neg))
    assert (result["skipped"], result["replaced"], result["created"]) == (1, 1, 0)


async def test_the_task_deleted_keeps_what_was_decided(client, proposed, db: AsyncSession) -> None:
    task, _, pos, _ = proposed
    proposal = (await rows(client, task))[0]["proposal"]
    await client.post(f"/api/proposals/{proposal['id']}/accept", json={})
    assert (await client.delete(f"/api/tasks/{task['id']}")).status_code == 204
    assert (await db.execute(select(func.count()).select_from(Proposal))).scalar_one() == 0
    assert (await db.execute(select(func.count()).select_from(ProposalDecision))).scalar_one() == 1


# ---- who may do what


async def test_only_editors_start_runs_and_annotators_see_the_proposals(client, proposed, db, login) -> None:
    task, run, pos, _ = proposed
    await share(db, DATASET, "u2", "annotator")
    await share(db, DATASET, "u3", "reader")
    login("u2", "bob")
    assert (await client.post(f"/api/tasks/{task['id']}/preannotations", json={"model": "x"})).status_code == 403
    assert (
        await client.post(f"/api/preannotations/{run['id']}/proposals", json={"items": [item(2, pos)]})
    ).status_code == 403
    assert (await client.patch(f"/api/preannotations/{run['id']}", json={"status": "stopped"})).status_code == 403
    assert (await client.delete(f"/api/preannotations/{run['id']}")).status_code == 403
    seen = (await client.get(f"/api/tasks/{task['id']}/preannotations")).json()
    assert [r["id"] for r in seen] == [run["id"]] and seen[0]["can_edit"] is False
    assert (await rows(client, task))[0]["proposal"] is not None
    login("u3", "eve")  # a reader sees no proposal and decides nothing
    assert (await client.get(f"/api/tasks/{task['id']}/preannotations")).status_code == 403
    assert (await rows(client, task))[0]["proposal"] is None
    proposal_id = (await db.execute(select(Proposal.id).limit(1))).scalar_one()
    assert (await client.post(f"/api/proposals/{proposal_id}/accept", json={})).status_code == 403


async def test_a_private_dataset_hides_its_runs_and_proposals(client, proposed, db, login) -> None:
    task, run, _, _ = proposed
    proposal_id = (await db.execute(select(Proposal.id).limit(1))).scalar_one()
    login("u9", "mallory")
    assert (await client.get(f"/api/preannotations/{run['id']}")).status_code == 404
    assert (await client.get(f"/api/tasks/{task['id']}/preannotations")).status_code == 404
    assert (await client.post(f"/api/proposals/{proposal_id}/reject", json={})).status_code == 404


async def test_a_closed_task_takes_no_decision(client, proposed) -> None:
    task, _, _, _ = proposed
    proposal = (await rows(client, task))[0]["proposal"]
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "closed"})
    assert (await client.post(f"/api/proposals/{proposal['id']}/accept", json={})).status_code == 409


async def test_a_table_task_gets_proposals_too(client, ready) -> None:
    task = await make(client, name="rows", type="row_label", text_column=None)
    run = await start(client, task)
    neg = label(task, "neg")
    await propose(client, run, item(1, neg))
    page = (await client.get(f"/api/tasks/{task['id']}/rows?split=train&filter=todo")).json()["rows"]
    assert page[1]["proposal"]["payload"]["label_id"] == neg and page[0]["proposal"] is None
