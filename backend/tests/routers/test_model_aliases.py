"""The aliases of a version: a name that points to a version, so that a client does not move when the alias does."""

from sqlalchemy import update

from app.models import ModelVersion
from tests.routers.test_model_versions import ADDRESS, CODE
from tests.routers.test_models import create, share

ALIASES = f"{ADDRESS}/aliases"


async def versions(client, count: int = 2) -> None:
    await create(client)
    for _ in range(count):
        assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE})).status_code == 201


async def point(client, alias: str, version) -> dict:
    response = await client.put(f"{ALIASES}/{alias}", json={"version": version})
    assert response.status_code == 200, response.text
    return response.json()


async def test_latest_is_there_by_itself_and_follows_the_highest_number(client, login) -> None:
    login("u1", "ada")
    await versions(client, 2)
    listed = (await client.get(ALIASES)).json()
    assert [(a["name"], a["version"], a["automatic"]) for a in listed] == [("latest", 2, True)]
    assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE})).status_code == 201
    assert (await client.get(ALIASES)).json()[0]["version"] == 3


async def test_an_alias_is_pointed_moved_and_removed_and_the_history_is_kept(client, login) -> None:
    login("u1", "ada")
    await versions(client, 3)
    first = await point(client, "production", 1)
    assert first["version"] == 1 and first["set_by_username"] == "ada" and not first["automatic"]
    await point(client, "production", 3)
    await point(client, "production", 3)  # already there: nothing moves, nothing is written
    await point(client, "staging", "production")  # by another alias
    assert (await client.delete(f"{ALIASES}/staging")).status_code == 204
    assert {a["name"]: a["version"] for a in (await client.get(ALIASES)).json()} == {"latest": 3, "production": 3}
    moves = (await client.get(f"{ALIASES}/moves")).json()
    assert [(m["alias"], m["action"], m["from_version"], m["to_version"]) for m in moves] == [
        ("staging", "removed", 3, None),
        ("staging", "set", None, 3),
        ("production", "set", 1, 3),
        ("production", "set", None, 1),
    ]
    only = (await client.get(f"{ALIASES}/moves", params={"alias": "production"})).json()
    assert len(only) == 2 and only[0]["moved_by_username"] == "ada"
    assert (await client.delete(f"{ALIASES}/staging")).status_code == 404


async def test_an_alias_is_accepted_where_a_version_number_is(client, login) -> None:
    login("u1", "ada")
    await versions(client, 3)
    await point(client, "production", 1)
    assert (await client.get(f"{ADDRESS}/versions/production")).json()["number"] == 1
    assert (await client.get(f"{ADDRESS}/versions/latest")).json()["number"] == 3
    assert (await client.get(f"{ADDRESS}/versions/2")).json()["number"] == 2
    assert (await client.get(f"{ADDRESS}/versions/nothing")).status_code == 404
    assert (await client.get(f"{ADDRESS}/files", params={"version": "production"})).status_code == 200
    assert (await client.get(f"{ADDRESS}/files", params={"version": "nothing"})).status_code == 404
    listed = await client.get(f"{ADDRESS}/evaluations", params={"version": "production"})
    assert listed.status_code == 200 and listed.json() == []
    declared = await client.post(
        f"{ADDRESS}/versions/production/evaluations",
        json={"task": "classification", "metrics": {"accuracy": 0.9}},
    )
    assert declared.status_code == 201 and declared.json()["version"] == 1


async def test_what_cannot_be_an_alias_is_refused(client, login) -> None:
    login("u1", "ada")
    await versions(client, 1)
    for alias in ("latest", "3", "Production", "-x", "a b", "x" * 51):
        response = await client.put(f"{ALIASES}/{alias}", json={"version": 1})
        assert response.status_code in (404, 422), alias
        assert (await client.get(f"{ADDRESS}/aliases/moves")).json() == []
    assert (await client.put(f"{ALIASES}/production", json={"version": 9})).status_code == 404
    assert (await client.put(f"{ALIASES}/production", json={"version": "nothing"})).status_code == 404
    assert (await client.put(f"{ALIASES}/production", json={"version": 1, "x": 1})).status_code == 422


async def test_a_version_that_is_not_ready_cannot_be_pointed_to(client, login, db) -> None:
    login("u1", "ada")
    await versions(client, 2)
    await db.execute(update(ModelVersion).where(ModelVersion.number == 2).values(status="failed"))
    await db.commit()
    refused = await client.put(f"{ALIASES}/production", json={"version": 2})
    assert refused.status_code == 409
    assert (await client.put(f"{ALIASES}/production", json={"version": 1})).status_code == 200


async def test_a_version_that_an_alias_points_to_cannot_be_deleted(client, login) -> None:
    login("u1", "ada")
    await versions(client, 2)
    await point(client, "production", 1)
    await point(client, "staging", 1)
    refused = await client.delete(f"{ADDRESS}/versions/1")
    assert refused.status_code == 409 and "production, staging" in refused.json()["detail"]
    assert (await client.delete(f"{ADDRESS}/versions/2")).status_code == 204  # only `latest` points there
    await client.delete(f"{ALIASES}/production")
    await client.delete(f"{ALIASES}/staging")
    assert (await client.delete(f"{ADDRESS}/versions/1")).status_code == 204


async def test_only_the_people_who_edit_move_an_alias_and_everybody_who_reads_sees_it(client, login, db) -> None:
    login("u1", "ada")
    await versions(client, 1)
    await point(client, "production", 1)
    await share(db, "ada/sentiment-fr", "u3", "reader")
    for user_id in ("u3", "u4"):
        login(user_id, "someone")
        assert (await client.put(f"{ALIASES}/production", json={"version": 1})).status_code == 403
        assert (await client.delete(f"{ALIASES}/production")).status_code == 403
        assert {a["name"] for a in (await client.get(ALIASES)).json()} == {"latest", "production"}
        assert (await client.get(f"{ADDRESS}/versions/production")).status_code == 200


async def test_the_aliases_go_with_the_model(client, login) -> None:
    login("u1", "ada")
    await versions(client, 1)
    await point(client, "production", 1)
    assert (await client.delete(ADDRESS)).status_code == 204
    assert (await client.get(ALIASES)).status_code == 404
