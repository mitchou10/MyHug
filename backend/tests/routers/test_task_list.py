"""The tasks of every dataset the person can see, with where they stand on each."""

import pytest

from tests.routers.test_annotations import DATASET, TASKS, answer_url, label, make
from tests.routers.test_annotations import ready as ready  # the dataset the tasks are made on
from tests.routers.test_dataset_files import work as work
from tests.routers.test_datasets import share

ALL = "/api/tasks"


async def total_of(client, task: dict) -> int:
    return (await client.get(f"/api/tasks/{task['id']}/progress")).json()["total"]


async def answer(client, task: dict, count: int) -> None:
    """Submits `count` rows of the train split (the dataset has more than that in all)."""
    for row in range(count):
        response = await client.put(answer_url(task, row=row), json={"label_id": label(task, "pos")})
        assert response.status_code == 200, response.text


async def names(client, **params) -> list[str]:
    response = await client.get(ALL, params=params)
    assert response.status_code == 200, response.text
    return [t["name"] for t in response.json()["items"]]


async def test_every_task_comes_with_its_dataset_and_how_far_people_got(client, ready, login) -> None:
    task = await make(client, name="Sentiment")
    await answer(client, task, 2)
    page = (await client.get(ALL)).json()
    assert (page["total"], len(page["items"])) == (1, 1)
    item = page["items"][0]
    assert (item["name"], item["dataset"], item["type"], item["status"]) == (
        "Sentiment",
        DATASET,
        "classification",
        "open",
    )
    assert item["labels"] and item["can_edit"] is True and item["can_annotate"] is True
    assert item["progress"] == {"total": await total_of(client, task), "mine_submitted": 2, "annotators": 1}
    # the same as the list of the dataset, with the progress
    assert {k: v for k, v in item.items() if k != "progress"} == (await client.get(TASKS)).json()[0]


async def test_a_task_of_a_private_dataset_is_listed_for_its_people_only(client, ready, login, db) -> None:
    await make(client, name="Sentiment")
    login("u2", "bob")
    assert await names(client) == []
    await share(db, DATASET, "u2", "annotator")
    assert await names(client) == ["Sentiment"]  # given access to the dataset
    item = (await client.get(ALL)).json()["items"][0]
    assert (item["can_edit"], item["can_annotate"], item["progress"]["mine_submitted"]) == (False, True, 0)
    login("u3", "root", admin=True)
    assert await names(client) == ["Sentiment"]  # an admin sees every dataset


async def test_the_status_is_where_i_stand_on_each_task(client, ready) -> None:
    todo = await make(client, name="Todo")
    doing = await make(client, name="Doing")
    done = await make(client, name="Done")
    closed = await make(client, name="Closed")
    await client.patch(f"/api/tasks/{closed['id']}", json={"status": "closed"})
    await answer(client, doing, 1)
    rows = await total_of(client, done)
    for split, count in (("train", 5), ("test", rows - 5)):
        for row in range(count):
            assert (
                await client.put(answer_url(done, split, row), json={"label_id": label(done, "pos")})
            ).status_code == 200
    assert todo and rows == 7  # five rows in train, two in test
    assert await names(client, status="todo") == ["Todo"]
    assert await names(client, status="doing") == ["Doing"]
    assert await names(client, status="done") == ["Done"]
    assert await names(client, status="closed") == ["Closed"]
    assert sorted(await names(client)) == ["Closed", "Doing", "Done", "Todo"]


async def test_the_list_is_searched_and_filtered(client, ready) -> None:
    await make(client, name="Sentiment")
    await make(client, name="Tone", labels=[{"name": "formal"}])
    assert await names(client, q="sent") == ["Sentiment"]
    assert await names(client, q="movie-reviews") != []  # the address of the dataset counts
    assert await names(client, q="nothing") == []
    assert sorted(await names(client, type="classification")) == ["Sentiment", "Tone"]
    assert await names(client, type="ner") == []
    assert len(await names(client, dataset=DATASET)) == 2
    assert await names(client, dataset="ada/other") == []
    assert len(await names(client, mine=True)) == 2


async def test_the_list_is_ordered_and_paged(client, ready) -> None:
    first = await make(client, name="First")
    await make(client, name="Second")
    await make(client, name="Third")
    await answer(client, first, 1)
    assert await names(client) == ["Third", "Second", "First"]  # the latest first
    assert (await names(client, sort="progress"))[-1] == "First"  # the one I started goes last
    page = (await client.get(ALL, params={"limit": 2, "offset": 2})).json()
    assert (page["total"], page["limit"], page["offset"], [t["name"] for t in page["items"]]) == (3, 2, 2, ["First"])


@pytest.mark.parametrize("params", [{"dataset": "no-slash"}, {"status": "later"}, {"sort": "random"}, {"limit": 0}])
async def test_a_wrong_filter_is_refused(client, login, params) -> None:
    login("u1", "ada")
    assert (await client.get(ALL, params=params)).status_code == 422


async def test_it_asks_to_be_logged_in(client) -> None:
    assert (await client.get(ALL)).status_code == 401
