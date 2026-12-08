from sqlalchemy import select

from app.models import ProposalDecision
from tests.routers.test_cells_and_columns import column_url, describe, label
from tests.routers.test_dataset_files import work as work
from tests.routers.test_preannotators import register, url
from tests.routers.test_tabular_annotation import ready as ready  # id, city, price: 5 rows in train

__all__ = ["ready", "work"]


async def give(client, task: dict, **changes):
    return await client.post(f"/api/tasks/{task['id']}/preannotations", json={"preannotator": "ada/schema", **changes})


async def claim(client) -> dict:
    response = await client.post(url("schema", "ada", "/claim"), json={})
    assert response.status_code == 200, response.text
    return response.json()


async def results(client, lease: str, proposals: list[dict]):
    return await client.post(url("schema", "ada", "/results"), json={"lease": lease, "proposals": proposals})


def column(name: str, place: int, **fields) -> dict:
    body = {"name": name, "value_type": "text", "formats": [], "description": "", **fields}
    return {"split": "columns", "row_index": place, "payload": {"column": body}, "confidence": 0.8}


async def started(client):
    assert (await register(client, "schema", task_types=["column_schema"])).status_code == 200
    task = await describe(client)
    run = await give(client, task)
    assert run.status_code == 201, run.text
    return task, run.json()


async def test_a_preannotator_is_given_the_columns_with_a_few_values_and_never_the_table(client, ready) -> None:
    task, run = await started(client)
    assert (run["expected"], run["queue"]["todo"]) == (3, 3)  # id, city, price
    batch = await claim(client)
    assert batch["task"]["type"] == "column_schema"
    assert [i["ref"] for i in batch["items"]] == ["columns:0", "columns:1", "columns:2"]
    id_, city, price = (i["column"] for i in batch["items"])
    assert (id_["name"], city["name"], price["name"]) == ("id", "city", "price")
    assert city["values"] == ["Paris", "lyon", "Nice", "Lille", "Brest"]
    assert price["values"] == ["300", "150", "n/a", "90", "210"] and city["dtype"]
    assert batch["items"][0]["text"] is None and batch["items"][0]["values"] is None


async def test_the_description_of_a_column_is_proposed_and_checked(client, ready, db) -> None:
    task, _ = await started(client)
    batch = await claim(client)
    feature = label(task, "feature")
    wrong_column = column("city", 2)  # the column at this place is price
    sent = (
        await results(
            client,
            batch["lease"],
            [
                column("price", 2, value_type="amount", unit="EUR", role_label_id=feature, description="Rent"),
                column("city", 1, formats=["Paris", "paris"]),
                wrong_column,
                column("id", 0, value_type="colour"),  # not a type: refused by the schema
            ][:3],
        )
    ).json()
    assert sent["kept"] == 2 and [r["index"] for r in sent["rejected"]] == [2]
    other = await results(
        client, batch["lease"], [column("id", 0, role_label_id="0" * 8 + "-0000-0000-0000-" + "0" * 12)]
    )
    assert other.json()["rejected"][0]["message"] == "This role is not a label of the task"
    mine = (await client.get(f"/api/tasks/{task['id']}/columns/proposals")).json()
    assert [p["payload"]["column"]["name"] for p in mine] == ["city", "price"]
    assert (await client.get(f"/api/tasks/{task['id']}/columns")).json() == []  # a proposal is not a description
    assert (await client.put(column_url(task), json={"value_type": "colour"})).status_code == 422


async def test_keeping_correcting_and_rejecting_a_description_are_decided_by_the_server(client, ready, db) -> None:
    task, _ = await started(client)
    batch = await claim(client)
    feature = label(task, "feature")
    await results(
        client,
        batch["lease"],
        [
            column("id", 0, value_type="identifier"),
            column("city", 1, description="A city"),
            column("price", 2, value_type="amount", unit="EUR", role_label_id=feature),
        ],
    )
    by = {
        p["payload"]["column"]["name"]: p["id"]
        for p in (await client.get(f"/api/tasks/{task['id']}/columns/proposals")).json()
    }
    kept = await client.put(
        column_url(task, "id"), json={"value_type": "identifier", "proposal_id": by["id"], "decision_ms": 800}
    )
    assert kept.status_code == 200, kept.text
    fixed = await client.put(
        column_url(task, "price"),
        json={"value_type": "amount", "unit": "USD", "role_label_id": feature, "proposal_id": by["price"]},
    )
    assert fixed.status_code == 200
    assert (await client.post(f"/api/proposals/{by['city']}/reject", json={})).status_code == 200
    decisions = {d.outcome: d for d in await db.scalars(select(ProposalDecision))}
    assert set(decisions) == {"accepted", "edited", "rejected"}
    assert (decisions["accepted"].edit_score, decisions["accepted"].task_type) == (0, "column_schema")
    assert decisions["accepted"].modality == "table" and decisions["accepted"].decision_ms == 800
    assert decisions["edited"].edit_score == 0.2  # one field of five: the unit
    assert (await client.get(f"/api/tasks/{task['id']}/columns/proposals")).json() == []
    again = await client.put(column_url(task, "id"), json={"value_type": "identifier", "proposal_id": by["id"]})
    assert again.status_code in (404, 409)  # it was decided
    stats = (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()["models"]
    assert (stats[0]["decided"], stats[0]["accepted"], stats[0]["edited"], stats[0]["rejected"]) == (3, 1, 1, 1)


async def test_a_proposal_of_a_column_is_not_kept_by_the_route_of_the_answers(client, ready) -> None:
    task, _ = await started(client)
    batch = await claim(client)
    await results(client, batch["lease"], [column("price", 2)])
    proposal = (await client.get(f"/api/tasks/{task['id']}/columns/proposals")).json()[0]
    refused = await client.post(f"/api/proposals/{proposal['id']}/accept", json={})
    assert refused.status_code == 422 and "describing the column" in refused.text


async def test_a_proposal_for_somebody_else_is_not_listed_and_a_wrong_proposal_is_refused(client, ready, login) -> None:
    task, _ = await started(client)
    batch = await claim(client)
    await results(client, batch["lease"], [column("price", 2), column("city", 1)])
    by = {
        p["payload"]["column"]["name"]: p["id"]
        for p in (await client.get(f"/api/tasks/{task['id']}/columns/proposals")).json()
    }
    mismatch = await client.put(column_url(task, "city"), json={"proposal_id": by["price"]})
    assert mismatch.status_code in (404, 422)  # the proposal is for another column
    login("u2", "bob")
    assert (await client.get(f"/api/tasks/{task['id']}/columns/proposals")).status_code in (403, 404)
