"""The collections: make, list, read, change and delete. A public one is seen by everybody, a private one by its owner
only, and only the owner changes or deletes."""

COLLECTIONS = "/api/collections"


async def make(client, title: str = "Sentiment in French", **fields) -> dict:
    response = await client.post(COLLECTIONS, json={"title": title, **fields})
    assert response.status_code == 201, response.text
    return response.json()


async def test_a_collection_is_made_in_my_name_with_an_address_from_its_title(client, login) -> None:
    login("u1", "ada")
    made = await make(client, "Analyse de sentiment en français", description="  Le point de départ.  ")
    assert made["owner"] == "ada" and made["slug"] == "analyse-de-sentiment-en-francais"
    assert made["title"] == "Analyse de sentiment en français" and made["description"] == "Le point de départ."
    assert made["visibility"] == "public" and made["can_edit"] is True and made["created_by_username"] == "ada"
    assert (await client.get(f"{COLLECTIONS}/ada/analyse-de-sentiment-en-francais")).json()["id"] == made["id"]


async def test_the_same_title_twice_gets_the_next_free_address(client, login) -> None:
    login("u1", "ada")
    slugs = [(await make(client, "Vision"))["slug"] for _ in range(3)]
    assert slugs == ["vision", "vision-2", "vision-3"]
    login("u2", "bob")
    assert (await make(client, "Vision"))["slug"] == "vision"  # an address is a person's own


async def test_a_title_with_nothing_to_make_an_address_of_is_refused_or_gets_a_default(client, login) -> None:
    login("u1", "ada")
    assert (await client.post(COLLECTIONS, json={"title": "   "})).status_code == 422
    assert (await client.post(COLLECTIONS, json={"title": "???"})).status_code == 422
    assert (await make(client, "日本語"))["slug"] == "collection"
    assert (await make(client, "日本語"))["slug"] == "collection-2"


async def test_a_bad_body_is_refused(client, login) -> None:
    login("u1", "ada")
    for body in (
        {},
        {"title": "x" * 201},
        {"title": "ok", "visibility": "secret"},
        {"title": "ok", "description": "x" * 5001},
        {"title": "ok", "owner": "bob"},
    ):
        assert (await client.post(COLLECTIONS, json=body)).status_code == 422, body


async def test_a_private_collection_is_seen_by_its_owner_only_not_even_by_an_admin(client, login) -> None:
    login("u1", "ada")
    await make(client, "Open")
    await make(client, "Secret", visibility="private")
    mine = {c["slug"] for c in (await client.get(COLLECTIONS)).json()["items"]}
    assert mine == {"open", "secret"}
    for user, name, admin in (("u2", "bob", False), ("u3", "root", True)):
        login(user, name, admin=admin)
        seen = {c["slug"] for c in (await client.get(COLLECTIONS)).json()["items"]}
        assert seen == {"open"}
        assert (await client.get(f"{COLLECTIONS}/ada/secret")).status_code == 404  # never "forbidden"
        assert (await client.get(f"{COLLECTIONS}/ada/open")).json()["can_edit"] is False
        assert (await client.patch(f"{COLLECTIONS}/ada/secret", json={"title": "x"})).status_code == 404
        assert (await client.delete(f"{COLLECTIONS}/ada/secret")).status_code == 404


async def test_the_list_is_searched_filtered_by_owner_and_paged_latest_changed_first(client, login) -> None:
    login("u1", "ada")
    await make(client, "Cats", description="Pictures of cats")
    await make(client, "Dogs")
    login("u2", "bob")
    await make(client, "Birds")
    login("u1", "ada")
    first = (await client.get(f"{COLLECTIONS}?limit=2")).json()
    assert first["total"] == 3 and [c["slug"] for c in first["items"]] == ["birds", "dogs"]
    assert [c["slug"] for c in (await client.get(f"{COLLECTIONS}?limit=2&offset=2")).json()["items"]] == ["cats"]
    assert [c["slug"] for c in (await client.get(f"{COLLECTIONS}?owner=ada")).json()["items"]] == ["dogs", "cats"]
    assert [c["slug"] for c in (await client.get(f"{COLLECTIONS}?q=pictures")).json()["items"]] == ["cats"]
    assert [c["slug"] for c in (await client.get(f"{COLLECTIONS}?q=bob/")).json()["items"]] == ["birds"]
    assert (await client.get(f"{COLLECTIONS}?q=100%25")).json()["total"] == 0  # a % is a % and not a joker
    assert (await client.get(f"{COLLECTIONS}?limit=0")).status_code == 422


async def test_the_owner_changes_a_collection_and_its_address_stays(client, login) -> None:
    login("u1", "ada")
    made = await make(client, "Old title")
    changed = await client.patch(
        f"{COLLECTIONS}/ada/old-title", json={"title": "New title", "visibility": "private", "description": "Why"}
    )
    assert changed.status_code == 200
    body = changed.json()
    assert (body["slug"], body["title"], body["visibility"], body["description"]) == (
        "old-title",
        "New title",
        "private",
        "Why",
    )
    assert body["updated_at"] > made["updated_at"]
    assert (await client.patch(f"{COLLECTIONS}/ada/old-title", json={"description": ""})).json()["description"] == ""


async def test_a_change_needs_something_to_change_and_no_null(client, login) -> None:
    login("u1", "ada")
    await make(client, "Mine")
    for body in ({}, {"title": None}, {"slug": "other"}, {"title": ""}):
        assert (await client.patch(f"{COLLECTIONS}/ada/mine", json=body)).status_code == 422, body


async def test_somebody_else_reads_a_public_collection_and_cannot_change_or_delete_it(client, login) -> None:
    login("u1", "ada")
    await make(client, "Shared")
    login("u2", "bob")
    assert (await client.patch(f"{COLLECTIONS}/ada/shared", json={"title": "Mine now"})).status_code == 403
    assert (await client.delete(f"{COLLECTIONS}/ada/shared")).status_code == 403
    login("u3", "root", admin=True)  # an admin is not its owner either
    assert (await client.delete(f"{COLLECTIONS}/ada/shared")).status_code == 403
    login("u1", "ada")
    assert (await client.get(f"{COLLECTIONS}/ada/shared")).json()["title"] == "Shared"


async def test_the_owner_deletes_a_collection_and_the_address_is_free_again(client, login) -> None:
    login("u1", "ada")
    await make(client, "Gone")
    assert (await client.delete(f"{COLLECTIONS}/ada/gone")).status_code == 204
    assert (await client.get(f"{COLLECTIONS}/ada/gone")).status_code == 404
    assert (await client.delete(f"{COLLECTIONS}/ada/gone")).status_code == 404
    assert (await make(client, "Gone"))["slug"] == "gone"


async def test_a_collection_that_does_not_exist_is_a_404(client, login) -> None:
    login("u1", "ada")
    assert (await client.get(f"{COLLECTIONS}/ada/nothing")).status_code == 404
    assert (await client.get(f"{COLLECTIONS}/nobody/nothing")).status_code == 404


async def test_nobody_logged_in_reads_nothing(client) -> None:
    assert (await client.get(COLLECTIONS)).status_code == 401
    assert (await client.post(COLLECTIONS, json={"title": "x"})).status_code == 401
