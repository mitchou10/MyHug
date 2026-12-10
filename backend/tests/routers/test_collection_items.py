"""What a collection holds: references to datasets and models, in an order, with a note. Only its owner changes them."""

from sqlalchemy import text

from app.config import settings
from tests.routers.test_collections import COLLECTIONS, make
from tests.routers.test_datasets import create as dataset
from tests.routers.test_models import create as model

ADA = f"{COLLECTIONS}/ada/reading"


async def stocked(client, login) -> None:
    """ada has a collection and, to put in it: two datasets and two models (one of each of bob's is private)."""
    login("u2", "bob")
    await dataset(client, "secret-rows", visibility="private")
    await dataset(client, "open-rows")
    await model(client, "secret-net", visibility="private")
    login("u1", "ada")
    await dataset(client, "reviews")
    await model(client, "mood")
    await make(client, "Reading")


async def add(client, type: str, ref: str, **fields):
    return await client.post(f"{ADA}/items", json={"type": type, "ref": ref, **fields})


async def refs(client, path: str = ADA) -> list[str]:
    return [f"{i['type']}:{i['ref']}" for i in (await client.get(path)).json()["items"]]


async def test_a_dataset_and_a_model_are_added_in_order_with_a_note(client, login) -> None:
    await stocked(client, login)
    first = await add(client, "dataset", "ada/reviews", note="  The start.  ")
    assert first.status_code == 201
    assert first.json() | {"added_at": None} == {
        "type": "dataset",
        "ref": "ada/reviews",
        "note": "The start.",
        "position": 0,
        "added_at": None,
    }
    assert (await add(client, "model", "ada/mood")).json()["position"] == 1
    assert (await add(client, "dataset", "bob/open-rows", note="Another")).status_code == 201
    detail = (await client.get(ADA)).json()
    assert detail["items_count"] == 3 and detail["can_edit"] is True
    assert [(i["type"], i["ref"], i["note"], i["position"]) for i in detail["items"]] == [
        ("dataset", "ada/reviews", "The start.", 0),
        ("model", "ada/mood", "", 1),
        ("dataset", "bob/open-rows", "Another", 2),
    ]


async def test_a_reference_is_lower_cased_and_a_bad_one_is_refused(client, login) -> None:
    await stocked(client, login)
    assert (await add(client, "dataset", "Ada/Reviews")).json()["ref"] == "ada/reviews"
    for body in (
        {"type": "dataset", "ref": "reviews"},
        {"type": "dataset", "ref": "a/b/c"},
        {"type": "dataset", "ref": "ada/ reviews"},
        {"type": "collection", "ref": "ada/reviews"},
        {"type": "model", "ref": "ada/mood", "note": "x" * 2001},
        {"type": "model", "ref": "ada/mood", "position": 3},
    ):
        assert (await client.post(f"{ADA}/items", json=body)).status_code == 422, body


async def test_the_same_item_twice_is_a_409_but_a_dataset_and_a_model_may_share_a_name(client, login) -> None:
    await stocked(client, login)
    await dataset(client, "mood")
    assert (await add(client, "model", "ada/mood")).status_code == 201
    assert (await add(client, "dataset", "ada/mood")).status_code == 201
    assert (await add(client, "model", "ada/mood")).status_code == 409
    assert await refs(client) == ["model:ada/mood", "dataset:ada/mood"]


async def test_something_the_person_cannot_see_or_that_does_not_exist_cannot_be_added(client, login) -> None:
    await stocked(client, login)
    for type, ref in (("dataset", "bob/secret-rows"), ("model", "bob/secret-net"), ("dataset", "nobody/nothing")):
        refused = await add(client, type, ref)
        assert refused.status_code == 422 and "cannot see it" in refused.json()["detail"], ref
    assert await refs(client) == []
    login("u2", "bob")  # bob sees his own private ones
    await make(client, "Mine")
    assert (
        await client.post(f"{COLLECTIONS}/bob/mine/items", json={"type": "dataset", "ref": "bob/secret-rows"})
    ).status_code == 201


async def test_an_item_that_becomes_private_or_is_deleted_stays_in_the_list(client, login, db) -> None:
    await stocked(client, login)
    await add(client, "dataset", "bob/open-rows")
    await add(client, "model", "ada/mood")
    await db.execute(text("UPDATE datasets SET visibility = 'private' WHERE name = 'open-rows'"))
    await db.execute(text("DELETE FROM models WHERE name = 'mood'"))
    await db.commit()
    assert await refs(client) == ["dataset:bob/open-rows", "model:ada/mood"]


async def test_a_note_is_written_and_taken_off(client, login) -> None:
    await stocked(client, login)
    await add(client, "dataset", "ada/reviews", note="Old")
    changed = await client.patch(f"{ADA}/items/dataset/ada/reviews", json={"note": " New "})
    assert changed.status_code == 200 and changed.json()["note"] == "New"
    assert (await client.patch(f"{ADA}/items/dataset/ada/reviews", json={"note": ""})).json()["note"] == ""
    for body in ({}, {"note": None}, {"position": -1}, {"type": "model"}):
        assert (await client.patch(f"{ADA}/items/dataset/ada/reviews", json=body)).status_code == 422, body
    assert (await client.patch(f"{ADA}/items/dataset/ada/other", json={"note": "x"})).status_code == 404


async def test_an_item_is_moved_to_a_place_and_the_others_keep_their_order(client, login) -> None:
    await stocked(client, login)
    await dataset(client, "second")
    await dataset(client, "third")
    for name in ("reviews", "second", "third"):
        await add(client, "dataset", f"ada/{name}")
    assert (await client.patch(f"{ADA}/items/dataset/ada/third", json={"position": 0})).json()["position"] == 0
    assert await refs(client) == ["dataset:ada/third", "dataset:ada/reviews", "dataset:ada/second"]
    await client.patch(f"{ADA}/items/dataset/ada/third", json={"position": 2})
    assert await refs(client) == ["dataset:ada/reviews", "dataset:ada/second", "dataset:ada/third"]
    assert (await client.patch(f"{ADA}/items/dataset/ada/third", json={"position": 3})).status_code == 422
    assert [i["position"] for i in (await client.get(ADA)).json()["items"]] == [0, 1, 2]


async def test_the_whole_order_is_replaced_in_one_call_and_must_name_every_item_once(client, login) -> None:
    await stocked(client, login)
    await add(client, "dataset", "ada/reviews")
    await add(client, "model", "ada/mood")
    a, b = {"type": "dataset", "ref": "ada/reviews"}, {"type": "model", "ref": "ada/mood"}
    done = await client.put(f"{ADA}/items", json={"items": [b, a]})
    assert done.status_code == 200 and [i["ref"] for i in done.json()] == ["ada/mood", "ada/reviews"]
    assert await refs(client) == ["model:ada/mood", "dataset:ada/reviews"]
    for items in ([a], [a, a], [a, b, {"type": "dataset", "ref": "ada/other"}], []):
        assert (await client.put(f"{ADA}/items", json={"items": items})).status_code == 422, items
    assert await refs(client) == ["model:ada/mood", "dataset:ada/reviews"]


async def test_an_item_is_taken_out_and_the_places_close_up(client, login) -> None:
    await stocked(client, login)
    await dataset(client, "second")
    for name in ("reviews", "second"):
        await add(client, "dataset", f"ada/{name}")
    await add(client, "model", "ada/mood")
    assert (await client.delete(f"{ADA}/items/dataset/ada/reviews")).status_code == 204
    assert [(i["ref"], i["position"]) for i in (await client.get(ADA)).json()["items"]] == [
        ("ada/second", 0),
        ("ada/mood", 1),
    ]
    assert (await client.delete(f"{ADA}/items/dataset/ada/reviews")).status_code == 404
    assert (await add(client, "dataset", "ada/reviews")).json()["position"] == 2  # at the end again


async def test_only_the_owner_changes_what_a_collection_holds(client, login) -> None:
    await stocked(client, login)
    await add(client, "dataset", "ada/reviews")
    login("u2", "bob")
    assert (await add(client, "dataset", "bob/open-rows")).status_code == 403
    assert (await client.patch(f"{ADA}/items/dataset/ada/reviews", json={"note": "x"})).status_code == 403
    assert (await client.delete(f"{ADA}/items/dataset/ada/reviews")).status_code == 403
    assert (await client.put(f"{ADA}/items", json={"items": []})).status_code == 403
    assert await refs(client) == ["dataset:ada/reviews"]  # he reads it, though
    login("u3", "root", admin=True)
    assert (await client.delete(f"{ADA}/items/dataset/ada/reviews")).status_code == 403


async def test_a_private_collection_gives_its_items_to_its_owner_only(client, login) -> None:
    await stocked(client, login)
    await add(client, "dataset", "ada/reviews")
    await client.patch(ADA, json={"visibility": "private"})
    login("u2", "bob")
    assert (await client.get(ADA)).status_code == 404
    for call in (
        client.post(f"{ADA}/items", json={"type": "dataset", "ref": "bob/open-rows"}),
        client.delete(f"{ADA}/items/dataset/ada/reviews"),
        client.put(f"{ADA}/items", json={"items": []}),
    ):
        assert (await call).status_code == 404


async def test_the_list_counts_the_items_and_a_change_makes_the_collection_the_latest_changed(client, login) -> None:
    await stocked(client, login)
    await make(client, "Newer")
    await add(client, "dataset", "ada/reviews")
    await add(client, "model", "ada/mood")
    listed = (await client.get(COLLECTIONS)).json()["items"]
    assert [(c["slug"], c["items_count"]) for c in listed] == [("reading", 2), ("newer", 0)]
    assert "items" not in listed[0]  # a list gives the count, the detail gives the items


async def test_a_collection_is_full_at_some_point(client, login, monkeypatch) -> None:
    monkeypatch.setattr(settings, "COLLECTION_ITEMS_MAX", 1)
    await stocked(client, login)
    assert (await add(client, "dataset", "ada/reviews")).status_code == 201
    full = await add(client, "model", "ada/mood")
    assert full.status_code == 422 and "at most 1" in full.json()["detail"]


async def test_deleting_a_collection_takes_its_items_with_it(client, login, db) -> None:
    await stocked(client, login)
    await add(client, "dataset", "ada/reviews")
    assert (await client.delete(ADA)).status_code == 204
    assert (await db.execute(text("SELECT count(*) FROM collection_items"))).scalar_one() == 0


async def test_the_list_can_be_limited_to_the_collections_that_hold_an_item(client, login) -> None:
    await stocked(client, login)
    await make(client, "Other")
    await add(client, "dataset", "ada/reviews")
    await add(client, "model", "ada/mood")
    held = lambda ref: client.get(f"{COLLECTIONS}?holds={ref}")  # noqa: E731
    assert [c["slug"] for c in (await held("dataset:ada/reviews")).json()["items"]] == ["reading"]
    assert [c["slug"] for c in (await held("model:ADA/mood")).json()["items"]] == ["reading"]
    assert (await held("model:ada/reviews")).json()["items"] == []
    assert (await held("nonsense")).status_code == 422
