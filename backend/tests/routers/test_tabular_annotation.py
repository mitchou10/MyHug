import hashlib

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Annotation
from tests.routers.test_dataset_files import part, push
from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_datasets import create as create_dataset
from tests.routers.test_datasets import share

DATASET = "ada/houses"
TASKS = f"/api/datasets/{DATASET}/tasks"
# A table of numbers and names, with cells that are missing in the way the files write it.
TRAIN = b"id,city,price\nh1,Paris,300\nh2,lyon,150\nh3,Nice,n/a\nh4,Lille,90\nh5,Brest,210\n"
TEST = b"id,city,price\nh6,Rennes,120\n"


@pytest.fixture
async def ready(client: httpx2.AsyncClient, login, work) -> None:
    login("u1", "ada")
    await create_dataset(client, name="houses", visibility="private")
    await push(client, part("train.csv", TRAIN), part("test.csv", TEST), address=f"/api/datasets/{DATASET}")
    await work()


async def make(client: httpx2.AsyncClient, **changes) -> dict:
    body = {"name": "quality", "type": "row_label", "labels": [{"name": "good"}, {"name": "bad"}]}
    response = await client.post(TASKS, json={**body, **changes})
    assert response.status_code == 201, response.text
    return response.json()


async def make_regression(client: httpx2.AsyncClient, **scale) -> dict:
    body = {"name": "value", "type": "regression", "scale": {"min": 0, "max": 500, "step": 10, **scale}}
    response = await client.post(TASKS, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def answer_url(task: dict, split: str = "train", row: int = 0) -> str:
    return f"/api/tasks/{task['id']}/rows/{split}/{row}/annotation"


def rows_url(task: dict) -> str:
    return f"/api/tasks/{task['id']}/rows"


# ---- the schema


async def test_the_schema_has_the_columns_the_worker_found(client, ready) -> None:
    schema = (await client.get(f"/api/datasets/{DATASET}/schema")).json()
    assert schema["version"] == 1 and schema["can_edit"]
    assert [(c["name"], c["position"], c["value_type"], c["is_row_key"]) for c in schema["columns"]] == [
        ("id", 0, "text", False),
        ("city", 1, "text", False),
        ("price", 2, "text", False),
    ]
    assert schema["columns"][0]["dtype"] == "string"
    assert schema["null_tokens"] == ["", "null", "NaN", "n/a"]


async def test_the_people_who_edit_the_dataset_say_what_its_columns_hold(client, ready) -> None:
    columns = [
        {"name": "id", "is_row_key": True, "value_type": "identifier", "formats": ["AD"]},
        {"name": "price", "value_type": "amount", "unit": "€", "description": " In euros ", "role": "target"},
    ]
    response = await client.put(
        f"/api/datasets/{DATASET}/schema", json={"columns": columns, "null_tokens": ["n/a", "?"]}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    by_name = {c["name"]: c for c in body["columns"]}
    assert (by_name["id"]["is_row_key"], by_name["id"]["formats"]) == (True, ["AD"])
    assert (by_name["price"]["unit"], by_name["price"]["description"], by_name["price"]["role"]) == (
        "€",
        "In euros",
        "target",
    )
    assert by_name["city"]["value_type"] == "text"  # not named: unchanged
    assert body["null_tokens"] == ["n/a", "?"]
    assert (await client.get(f"/api/datasets/{DATASET}/schema")).json() == body


async def test_a_schema_is_refused_when_it_names_a_column_that_does_not_exist_or_two_keys(client, ready) -> None:
    url = f"/api/datasets/{DATASET}/schema"
    assert (await client.put(url, json={"columns": [{"name": "nope"}]})).status_code == 422
    assert (await client.put(url, json={"columns": [{"name": "id"}, {"name": "id"}]})).status_code == 422
    keys = [{"name": "id", "is_row_key": True}, {"name": "city", "is_row_key": True}]
    assert (await client.put(url, json={"columns": keys})).status_code == 422
    assert (await client.put(url, json={"columns": [{"name": "id", "value_type": "email"}]})).status_code == 422


async def test_only_the_people_who_edit_change_the_schema(client, ready, login, db: AsyncSession) -> None:
    await share(db, DATASET, "u2", "reader")
    login("u2", "bob")
    assert (await client.get(f"/api/datasets/{DATASET}/schema")).json()["can_edit"] is False
    assert (await client.put(f"/api/datasets/{DATASET}/schema", json={"columns": []})).status_code == 403
    login("u3", "eve")
    assert (await client.get(f"/api/datasets/{DATASET}/schema")).status_code == 404  # private: it does not exist


# ---- rows of a table


async def test_the_rows_of_a_table_come_with_all_their_cells(client, ready) -> None:
    task = await make(client)
    assert task["config"] == {}
    page = (await client.get(rows_url(task), params={"limit": 2})).json()
    assert (page["split"], page["total"], page["columns"]) == ("train", 5, ["id", "city", "price"])
    assert [(r["row_index"], r["values"], r["mine"]) for r in page["rows"]] == [
        (0, ["h1", "Paris", 300], None),
        (1, ["h2", "lyon", 150], None),
    ]
    test = (await client.get(rows_url(task), params={"split": "test"})).json()
    assert [r["values"][0] for r in test["rows"]] == ["h6"]


async def test_a_table_is_read_by_windows_of_at_most_200_rows(client, ready) -> None:
    task = await make(client)
    assert (await client.get(rows_url(task), params={"limit": 201})).status_code == 422
    page = (await client.get(rows_url(task), params={"offset": 3, "limit": 200})).json()
    assert [r["row_index"] for r in page["rows"]] == [3, 4]


async def test_a_task_on_a_table_has_no_text_column_and_a_task_on_a_text_needs_one(client, ready) -> None:
    body = {"name": "x", "type": "row_label", "labels": [{"name": "a"}], "text_column": "city"}
    assert (await client.post(TASKS, json=body)).status_code == 422
    assert (
        await client.post(TASKS, json={"name": "x", "type": "classification", "labels": [{"name": "a"}]})
    ).status_code == 422
    assert (await client.post(TASKS, json={"name": "x", "type": "row_label"})).status_code == 422  # labels are needed


# ---- row_label


async def test_a_row_is_given_a_label_and_keeps_its_key(client, ready, db: AsyncSession) -> None:
    await client.put(f"/api/datasets/{DATASET}/schema", json={"columns": [{"name": "id", "is_row_key": True}]})
    task = await make(client)
    good = next(x["id"] for x in task["labels"] if x["name"] == "good")
    response = await client.put(answer_url(task, row=2), json={"label_id": good, "reason": "complete"})
    assert response.status_code == 200, response.text
    assert response.json()["label_id"] == good and response.json()["value"] is None
    stored = (await db.execute(select(Annotation))).scalar_one()
    assert stored.row_key == "h3"
    assert stored.text_sha256 == hashlib.sha256(b'["h3", "Nice", "n/a"]').hexdigest()
    page = (await client.get(rows_url(task))).json()
    assert page["rows"][2]["mine"]["label_id"] == good
    # a label or nothing: a number, passages or pairs are not its answer
    assert (await client.put(answer_url(task), json={"value": 3})).status_code == 422
    assert (await client.put(answer_url(task), json={"spans": []})).status_code == 422


# ---- regression


async def test_a_regression_has_a_scale_that_is_checked(client, ready) -> None:
    task = await make_regression(client, unit="€", min_label="cheap", max_label="dear")
    assert task["config"] == {"min": 0, "max": 500, "step": 10, "unit": "€", "min_label": "cheap", "max_label": "dear"}
    assert task["labels"] == []
    for scale in (
        {"min": 5, "max": 5},
        {"min": 9, "max": 1},
        {"min": 0, "max": 1, "step": 0},
        {"min": 0, "max": 1, "step": -1},
    ):
        response = await client.post(TASKS, json={"name": "bad", "type": "regression", "scale": scale})
        assert response.status_code == 422, scale
    assert (await client.post(TASKS, json={"name": "bad", "type": "regression"})).status_code == 422
    assert (
        await client.post(
            TASKS, json={"name": "bad", "type": "regression", "scale": {"min": 0, "max": 1}, "labels": [{"name": "a"}]}
        )
    ).status_code == 422
    other = {"name": "c", "type": "row_label", "labels": [{"name": "a"}], "scale": {"min": 0, "max": 1}}
    assert (await client.post(TASKS, json=other)).status_code == 422


async def test_a_number_within_the_scale_is_kept_and_rounded(client, ready) -> None:
    task = await make_regression(client)
    first = await client.put(answer_url(task), json={"value": 123.4567891, "reason": "seems fair"})
    assert first.status_code == 200, first.text
    assert first.json()["value"] == 123.456789 and first.json()["label_id"] is None
    # not a multiple of the step: accepted
    assert (await client.put(answer_url(task), json={"value": 0.05})).json()["value"] == 0.05
    assert (await client.get(rows_url(task))).json()["rows"][0]["mine"]["value"] == 0.05


async def test_a_number_outside_of_the_scale_or_missing_is_refused(client, ready) -> None:
    task = await make_regression(client)
    assert (await client.put(answer_url(task), json={"value": 501})).status_code == 422
    assert (await client.put(answer_url(task), json={"value": -1})).status_code == 422
    assert (await client.put(answer_url(task), json={"status": "submitted"})).status_code == 422
    assert (await client.put(answer_url(task), json={"status": "draft"})).json()["value"] is None
    label = (await make(client, name="labelled"))["labels"][0]["id"]
    assert (await client.put(answer_url(task), json={"value": 1, "label_id": label})).status_code == 422


async def test_changing_the_scale_leaves_the_values_already_given(client, ready) -> None:
    task = await make_regression(client)
    await client.put(answer_url(task), json={"value": 400})
    changed = await client.patch(f"/api/tasks/{task['id']}", json={"scale": {"min": 0, "max": 100, "step": 1}})
    assert changed.status_code == 200, changed.text
    assert changed.json()["config"]["max"] == 100
    assert (await client.get(rows_url(task))).json()["rows"][0]["mine"]["value"] == 400  # kept, now out of the scale
    assert (await client.put(answer_url(task), json={"value": 400})).status_code == 422
    assert (await client.patch(f"/api/tasks/{task['id']}", json={"scale": {"min": 3, "max": 2}})).status_code == 422
    plain = await make(client, name="plain")
    assert (await client.patch(f"/api/tasks/{plain['id']}", json={"scale": {"min": 0, "max": 1}})).status_code == 422


# ---- filter and sort


async def test_the_rows_are_filtered_by_what_i_answered(client, ready) -> None:
    task = await make_regression(client)
    for row in (1, 3):
        await client.put(answer_url(task, row=row), json={"value": 10 * row})
    await client.put(answer_url(task, row=2), json={"status": "draft"})  # a draft is not done
    done = (await client.get(rows_url(task), params={"filter": "done"})).json()
    assert (done["total"], [r["row_index"] for r in done["rows"]]) == (2, [1, 3])
    assert [r["mine"]["value"] for r in done["rows"]] == [10, 30]
    todo = (await client.get(rows_url(task), params={"filter": "todo"})).json()
    assert (todo["total"], [r["row_index"] for r in todo["rows"]]) == (3, [0, 2, 4])
    page = (await client.get(rows_url(task), params={"filter": "todo", "offset": 1, "limit": 1})).json()
    assert [r["row_index"] for r in page["rows"]] == [2]
    last = (await client.get(rows_url(task), params={"filter": "todo", "offset": 2, "limit": 5})).json()
    assert [r["row_index"] for r in last["rows"]] == [4]
    assert (await client.get(rows_url(task), params={"filter": "other"})).status_code == 422


async def test_the_rows_are_sorted_by_a_column_with_the_missing_values_last(client, ready) -> None:
    task = await make_regression(client)
    asc = (await client.get(rows_url(task), params={"sort": "price"})).json()
    assert [r["values"][2] for r in asc["rows"]] == [90, 150, 210, 300, "n/a"]
    desc = (await client.get(rows_url(task), params={"sort": "price", "descending": True})).json()
    assert [r["values"][2] for r in desc["rows"]] == [300, 210, 150, 90, "n/a"]
    assert [r["row_index"] for r in desc["rows"]] == [
        0,
        4,
        1,
        3,
        2,
    ]  # the index of the row in the file, not in the page
    names = (await client.get(rows_url(task), params={"sort": "city"})).json()
    assert [r["values"][1] for r in names["rows"]] == ["Brest", "Lille", "lyon", "Nice", "Paris"]
    window = (await client.get(rows_url(task), params={"sort": "price", "offset": 1, "limit": 2})).json()
    assert [r["values"][2] for r in window["rows"]] == [150, 210]
    assert (await client.get(rows_url(task), params={"sort": "nope"})).status_code == 422


async def test_sorting_and_filtering_go_together(client, ready) -> None:
    task = await make_regression(client)
    for row in (0, 1):
        await client.put(answer_url(task, row=row), json={"value": 5})
    page = (await client.get(rows_url(task), params={"sort": "price", "filter": "todo"})).json()
    assert [r["values"][2] for r in page["rows"]] == [90, 210, "n/a"] and page["total"] == 3


async def test_a_text_cannot_be_filtered_or_sorted(client, ready) -> None:
    text = await client.post(
        TASKS, json={"name": "t", "type": "classification", "text_column": "city", "labels": [{"name": "a"}]}
    )
    task = text.json()
    assert (await client.get(rows_url(task), params={"filter": "done"})).status_code == 422
    assert (await client.get(rows_url(task), params={"sort": "city"})).status_code == 422
    assert (await client.get(rows_url(task))).status_code == 200
