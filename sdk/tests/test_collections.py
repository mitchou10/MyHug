import pytest

from myhug import errors
from tests.helpers import collect, run


def seed(platform):
    platform.collections.add("ada", "reading", "Reading", items=[("dataset", "ada/reviews"), ("model", "lab/mood")])
    platform.collections.add("lab", "roads", "Roads", items=[("model", "lab/mood")])
    platform.collections.add("lab", "secret", "Secret", visibility="private")


async def test_the_collections_i_can_see_are_listed_and_filtered(driver, platform) -> None:
    seed(platform)
    every = await collect(driver, lambda: driver.client.collections.list())
    assert sorted(c.slug for c in every) == ["reading", "roads"]  # not the private one of somebody else
    mine = await collect(driver, lambda: driver.client.collections.list(owner="ada", q="Read"))
    assert [c.slug for c in mine] == ["reading"]
    holding = await collect(driver, lambda: driver.client.collections.list(holds=("model", "lab/mood")))
    assert sorted(c.slug for c in holding) == ["reading", "roads"]
    assert [c.items_count for c in mine] == [2]
    with pytest.raises(ValueError):
        await collect(driver, lambda: driver.client.collections.list(holds=("table", "a/b")))


async def test_a_collection_is_read_with_its_items_in_order(driver, platform) -> None:
    seed(platform)
    found = await run(driver, driver.client.collections.get, "ada/reading")
    assert (found.address, found.info.title, found.info.can_edit) == ("ada/reading", "Reading", True)
    assert [(i.type.value, i.ref) for i in found.items] == [("dataset", "ada/reviews"), ("model", "lab/mood")]
    for address in ("lab/secret", "ada/nothing"):
        with pytest.raises(errors.NotFound):
            await run(driver, driver.client.collections.get, address)
    with pytest.raises(ValueError):
        await run(driver, driver.client.collections.get, "no-slash")


async def test_a_collection_is_made_changed_and_deleted(driver, platform) -> None:
    made = await run(
        driver, driver.client.collections.create, "Sentiment in French", description="Start here.", visibility="private"
    )
    assert (made.address, made.info.visibility.value, made.items) == ("ada/sentiment-in-french", "private", [])
    changed = await run(driver, made.update, title="Sentiment", visibility="public")
    assert (changed.info.title, changed.info.visibility.value, changed.info.description) == (
        "Sentiment",
        "public",
        "Start here.",
    )
    await run(driver, made.delete)
    with pytest.raises(errors.NotFound):
        await run(driver, driver.client.collections.get, made.address)


async def test_items_are_added_annotated_moved_and_removed(driver, platform) -> None:
    seed(platform)
    c = await run(driver, driver.client.collections.get, "ada/reading")
    added = await run(driver, c.add, "model", "lab/other", note="Faster.")
    assert (added.ref, added.note) == ("lab/other", "Faster.")
    assert [i.ref for i in c.items] == ["ada/reviews", "lab/mood", "lab/other"]  # the collection is read again
    with pytest.raises(errors.Conflict):
        await run(driver, c.add, "model", "lab/other")
    await run(driver, c.set_note, "model", "lab/other", "Slower.")
    assert c.items[2].note == "Slower."
    await run(driver, c.move, "model", "lab/other", 0)
    assert [i.ref for i in c.items] == ["lab/other", "ada/reviews", "lab/mood"]
    await run(driver, c.reorder, [("model", "lab/mood"), ("dataset", "ada/reviews"), ("model", "lab/other")])
    assert [i.ref for i in c.items] == ["lab/mood", "ada/reviews", "lab/other"]
    with pytest.raises(errors.Invalid):
        await run(driver, c.reorder, [("model", "lab/mood")])
    await run(driver, c.remove, "model", "lab/other")
    assert [i.ref for i in c.items] == ["lab/mood", "ada/reviews"]
    with pytest.raises(errors.NotFound):
        await run(driver, c.remove, "model", "lab/other")
    for wrong in (("table", "a/b"), ("model", "no-slash")):
        with pytest.raises(ValueError):
            await run(driver, c.add, *wrong)


async def test_only_the_owner_changes_a_collection_and_anybody_who_sees_it_likes_it(driver, platform) -> None:
    seed(platform)
    other = await run(driver, driver.client.collections.get, "lab/roads")
    with pytest.raises(errors.PermissionDenied):
        await run(driver, other.add, "model", "lab/x")
    with pytest.raises(errors.PermissionDenied):
        await run(driver, other.update, title="Mine now")
    assert await run(driver, other.like) == 1
    assert await run(driver, other.like) == 1
    assert await run(driver, other.unlike) == 0
