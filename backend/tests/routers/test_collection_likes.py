"""Liking a collection: once for each person, counted, and only for one the person can see."""

from sqlalchemy import text

from tests.routers.test_collections import COLLECTIONS, make

OPEN = f"{COLLECTIONS}/ada/open"
SECRET = f"{COLLECTIONS}/ada/secret"


async def two(client, login) -> None:
    login("u1", "ada")
    await make(client, "Open")
    await make(client, "Secret", visibility="private")


async def test_a_like_is_counted_once_for_each_person_and_taking_it_back_counts_down(client, login) -> None:
    await two(client, login)
    assert (await client.put(f"{OPEN}/like")).json() == {"liked": True, "likes": 1}
    assert (await client.put(f"{OPEN}/like")).json() == {"liked": True, "likes": 1}  # again: nothing changes
    login("u2", "bob")
    assert (await client.put(f"{OPEN}/like")).json() == {"liked": True, "likes": 2}
    assert (await client.delete(f"{OPEN}/like")).json() == {"liked": False, "likes": 1}
    assert (await client.delete(f"{OPEN}/like")).json() == {"liked": False, "likes": 1}  # again: nothing changes
    login("u1", "ada")
    assert (await client.delete(f"{OPEN}/like")).json() == {"liked": False, "likes": 0}


async def test_the_count_and_whether_i_like_it_are_in_the_detail_and_the_list(client, login) -> None:
    await two(client, login)
    await client.put(f"{OPEN}/like")
    login("u2", "bob")
    detail = (await client.get(OPEN)).json()
    assert (detail["likes"], detail["liked_by_me"]) == (1, False)
    await client.put(f"{OPEN}/like")
    detail = (await client.get(OPEN)).json()
    assert (detail["likes"], detail["liked_by_me"]) == (2, True)
    listed = {c["slug"]: (c["likes"], c["liked_by_me"]) for c in (await client.get(COLLECTIONS)).json()["items"]}
    assert listed == {"open": (2, True)}
    login("u3", "eve")
    assert (await client.get(OPEN)).json()["liked_by_me"] is False


async def test_a_change_to_a_collection_keeps_its_likes_in_the_answer(client, login) -> None:
    await two(client, login)
    await client.put(f"{OPEN}/like")
    changed = (await client.patch(OPEN, json={"description": "New"})).json()
    assert (changed["likes"], changed["liked_by_me"]) == (1, True)
    assert (await make(client, "Fresh"))["likes"] == 0


async def test_a_private_collection_is_liked_by_its_owner_only(client, login) -> None:
    await two(client, login)
    assert (await client.put(f"{SECRET}/like")).json() == {"liked": True, "likes": 1}
    for user, name, admin in (("u2", "bob", False), ("u3", "root", True)):
        login(user, name, admin=admin)
        assert (await client.put(f"{SECRET}/like")).status_code == 404
        assert (await client.delete(f"{SECRET}/like")).status_code == 404
    login("u1", "ada")
    assert (await client.get(SECRET)).json()["likes"] == 1


async def test_a_collection_made_private_keeps_the_likes_it_had(client, login) -> None:
    await two(client, login)
    login("u2", "bob")
    await client.put(f"{OPEN}/like")
    login("u1", "ada")
    await client.patch(OPEN, json={"visibility": "private"})
    assert (await client.get(OPEN)).json()["likes"] == 1
    login("u2", "bob")
    assert (await client.put(f"{OPEN}/like")).status_code == 404  # he cannot see it any more


async def test_the_list_is_sorted_by_likes_or_by_the_latest_change(client, login) -> None:
    login("u1", "ada")
    for title in ("First", "Second", "Third"):
        await make(client, title)
    login("u2", "bob")
    await client.put(f"{COLLECTIONS}/ada/first/like")
    login("u3", "eve")
    await client.put(f"{COLLECTIONS}/ada/first/like")
    await client.put(f"{COLLECTIONS}/ada/second/like")
    by_likes = (await client.get(f"{COLLECTIONS}?sort=likes")).json()["items"]
    assert [(c["slug"], c["likes"]) for c in by_likes] == [("first", 2), ("second", 1), ("third", 0)]
    latest = (await client.get(f"{COLLECTIONS}?sort=updated")).json()["items"]
    assert [c["slug"] for c in latest] == ["third", "second", "first"]
    assert [c["slug"] for c in (await client.get(COLLECTIONS)).json()["items"]] == ["third", "second", "first"]
    assert (await client.get(f"{COLLECTIONS}?sort=random")).status_code == 422


async def test_a_collection_that_does_not_exist_cannot_be_liked_and_deleting_it_takes_its_likes(
    client, login, db
) -> None:
    await two(client, login)
    assert (await client.put(f"{COLLECTIONS}/ada/nothing/like")).status_code == 404
    await client.put(f"{OPEN}/like")
    assert (await client.delete(OPEN)).status_code == 204
    assert (await db.execute(text("SELECT count(*) FROM collection_likes"))).scalar_one() == 0
