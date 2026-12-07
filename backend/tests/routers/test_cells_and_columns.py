from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AnnotationCell
from tests.routers.test_dataset_files import work as work  # the worker that reads the files
from tests.routers.test_datasets import share
from tests.routers.test_tabular_annotation import DATASET, TASKS, answer_url, make, rows_url
from tests.routers.test_tabular_annotation import ready as ready


async def review(client, **changes) -> dict:
    labels = [{"name": "wrong"}, {"name": "missing"}]
    return await make(client, **{"name": "review", "type": "cell_review", "labels": labels, **changes})


def label(task: dict, name: str) -> str:
    return next(x["id"] for x in task["labels"] if x["name"] == name)


# ---- the review of cells


async def test_a_review_has_issue_labels_and_no_text_column(client, ready) -> None:
    task = await review(client)
    assert task["type"] == "cell_review" and task["config"] == {}
    assert (await client.post(TASKS, json={"name": "x", "type": "cell_review"})).status_code == 422
    body = {"name": "x", "type": "cell_review", "labels": [{"name": "a"}], "text_column": "city"}
    assert (await client.post(TASKS, json=body)).status_code == 422


async def test_flagged_cells_keep_a_copy_of_the_cell_the_server_read(client, ready) -> None:
    task = await review(client)
    wrong, missing = label(task, "wrong"), label(task, "missing")
    cells = [
        {"column": "price", "issue_label_id": missing, "corrected_value": " 120 ", "reason": "n/a is not a price"},
        {"column": "city", "issue_label_id": wrong, "corrected_value": "Nice (06)"},
    ]
    response = await client.put(answer_url(task, row=2), json={"cells": cells})
    assert response.status_code == 200, response.text
    body = response.json()
    # in the order of the columns, with the cell as the file has it, whatever the client says
    assert [(c["column"], c["position"], c["original_value"], c["corrected_value"]) for c in body["cells"]] == [
        ("city", 1, "Nice", "Nice (06)"),
        ("price", 2, "n/a", "120"),
    ]
    assert body["cells"][1]["reason"] == "n/a is not a price" and body["cell_warnings"] == []
    page = (await client.get(rows_url(task))).json()
    assert [c["column"] for c in page["rows"][2]["mine"]["cells"]] == ["city", "price"]
    assert page["rows"][0]["mine"] is None


async def test_sending_the_cells_again_replaces_them_and_taking_the_answer_back_removes_them(
    client,
    ready,
    db: AsyncSession,
) -> None:
    task = await review(client)
    wrong = label(task, "wrong")
    await client.put(answer_url(task), json={"cells": [{"column": "city", "issue_label_id": wrong}]})
    again = await client.put(answer_url(task), json={"cells": [{"column": "price", "issue_label_id": wrong}]})
    assert [c["column"] for c in again.json()["cells"]] == ["price"]
    assert (await db.execute(select(func.count()).select_from(AnnotationCell))).scalar_one() == 1
    assert (await client.delete(answer_url(task))).status_code == 204
    assert (await db.execute(select(func.count()).select_from(AnnotationCell))).scalar_one() == 0


async def test_bad_cells_are_refused(client, ready) -> None:
    task = await review(client)
    wrong = label(task, "wrong")
    other = label(await review(client, name="other"), "wrong")
    for cells in (
        [],
        [{"column": "nope", "issue_label_id": wrong}],
        [{"column": "city", "issue_label_id": wrong}, {"column": "city", "issue_label_id": wrong}],
        [{"column": "city", "issue_label_id": other}],
    ):
        assert (await client.put(answer_url(task), json={"cells": cells})).status_code == 422, cells
    assert (await client.put(answer_url(task), json={"cells": [], "status": "draft"})).status_code == 200
    assert (await client.put(answer_url(task), json={"label_id": wrong})).status_code == 422
    assert (await client.put(answer_url(task), json={"value": 1})).status_code == 422
    classification = await make(client, name="other kind")
    assert (await client.put(answer_url(classification), json={"cells": []})).status_code == 422


async def test_a_corrected_value_that_breaks_the_formats_of_its_column_is_kept_with_a_warning(
    client,
    ready,
) -> None:
    columns = [{"name": "price", "value_type": "number", "formats": ["D+", "D+.DD"]}]
    await client.put(f"/api/datasets/{DATASET}/schema", json={"columns": columns})
    task = await review(client)
    missing = label(task, "missing")
    bad = await client.put(
        answer_url(task), json={"cells": [{"column": "price", "issue_label_id": missing, "corrected_value": "12,5"}]}
    )
    assert bad.status_code == 200
    assert bad.json()["cells"][0]["corrected_value"] == "12,5"
    assert bad.json()["cell_warnings"] == [
        {"column": "price", "value": "12,5", "formats": ["D+", "D+.DD"], "code": "format_mismatch"}
    ]
    good = await client.put(
        answer_url(task), json={"cells": [{"column": "price", "issue_label_id": missing, "corrected_value": "12.50"}]}
    )
    assert good.json()["cell_warnings"] == []
    free = await client.put(
        answer_url(task), json={"cells": [{"column": "city", "issue_label_id": missing, "corrected_value": "x"}]}
    )
    assert free.json()["cell_warnings"] == []  # a column without formats accepts anything


async def test_the_rows_where_i_flagged_a_cell_and_the_progress_by_issue(client, ready) -> None:
    task = await review(client)
    wrong, missing = label(task, "wrong"), label(task, "missing")
    await client.put(answer_url(task, row=1), json={"cells": [{"column": "city", "issue_label_id": wrong}]})
    await client.put(
        answer_url(task, row=3),
        json={"cells": [{"column": "city", "issue_label_id": wrong}, {"column": "price", "issue_label_id": missing}]},
    )
    flagged = (await client.get(rows_url(task), params={"filter": "flagged"})).json()
    assert (flagged["total"], [r["row_index"] for r in flagged["rows"]]) == (2, [1, 3])
    todo = (await client.get(rows_url(task), params={"filter": "todo"})).json()
    assert [r["row_index"] for r in todo["rows"]] == [0, 2, 4]
    by_label = {
        x["label_id"]: x["answers"] for x in (await client.get(f"/api/tasks/{task['id']}/progress")).json()["by_label"]
    }
    assert by_label == {wrong: 2, missing: 1}  # rows that have at least one cell with this issue
    plain = await make(client, name="plain")
    assert (await client.get(rows_url(plain), params={"filter": "flagged"})).status_code == 422


# ---- the description of the columns


async def describe(client) -> dict:
    labels = [{"name": "feature"}, {"name": "target"}]
    return await make(client, name="columns", type="column_schema", labels=labels)


def column_url(task: dict, column: str = "price") -> str:
    return f"/api/tasks/{task['id']}/columns/{column}"


async def test_a_task_that_describes_the_columns_has_no_rows(client, ready) -> None:
    task = await describe(client)
    assert task["type"] == "column_schema" and task["config"] == {}
    assert (await client.get(rows_url(task))).status_code == 422
    assert (await client.put(answer_url(task), json={"label_id": label(task, "feature")})).status_code == 422
    progress = (await client.get(f"/api/tasks/{task['id']}/progress")).json()
    assert (progress["total"], progress["mine"], progress["answered_rows"], progress["annotators"]) == (3, 0, 0, 0)


async def test_a_column_is_described_replaced_and_taken_back(client, ready) -> None:
    task = await describe(client)
    body = {
        "role_label_id": label(task, "target"),
        "value_type": "amount",
        "formats": ["D+.DD"],
        "unit": " € ",
        "description": " Price ",
    }
    first = await client.put(column_url(task), json=body)
    assert first.status_code == 200, first.text
    assert (first.json()["unit"], first.json()["description"], first.json()["value_type"]) == ("€", "Price", "amount")
    again = await client.put(column_url(task), json={**body, "value_type": "number"})
    assert again.json()["value_type"] == "number"
    mine = (await client.get(f"/api/tasks/{task['id']}/columns")).json()
    assert [(c["column"], c["value_type"]) for c in mine] == [("price", "number")]
    progress = (await client.get(f"/api/tasks/{task['id']}/progress")).json()
    assert (progress["mine"], progress["answered_rows"], progress["annotators"]) == (1, 1, 1)
    assert progress["by_label"] == [{"label_id": label(task, "target"), "answers": 1}]
    assert (await client.delete(column_url(task))).status_code == 204
    assert (await client.get(f"/api/tasks/{task['id']}/columns")).json() == []


async def test_a_bad_description_is_refused(client, ready) -> None:
    task = await describe(client)
    other = label(await describe_other(client), "feature")
    assert (await client.put(column_url(task, "nope"), json={})).status_code == 422
    assert (await client.put(column_url(task), json={"role_label_id": other})).status_code == 422
    assert (await client.put(column_url(task), json={"value_type": "email"})).status_code == 422
    await client.patch(f"/api/tasks/{task['id']}", json={"status": "closed"})
    assert (await client.put(column_url(task), json={})).status_code == 409
    text = await make(client, name="a text", type="classification", text_column="city")
    assert (await client.put(column_url(text), json={})).status_code == 422


async def describe_other(client) -> dict:
    return await make(client, name="other", type="column_schema", labels=[{"name": "feature"}])


async def test_the_people_who_edit_see_the_proposals_and_where_they_disagree(
    client, ready, login, db: AsyncSession
) -> None:
    task = await describe(client)
    await share(db, DATASET, "u2", "annotator")
    await client.put(
        column_url(task), json={"value_type": "amount", "unit": "€", "role_label_id": label(task, "target")}
    )
    await client.put(column_url(task, "city"), json={"value_type": "text"})
    login("u2", "bob")
    await client.put(
        column_url(task), json={"value_type": "number", "unit": "€", "role_label_id": label(task, "target")}
    )
    await client.put(column_url(task, "city"), json={"value_type": "text"})
    assert (await client.get(f"/api/tasks/{task['id']}/columns/summary")).status_code == 403
    login("u1", "ada")
    summary = (await client.get(f"/api/tasks/{task['id']}/columns/summary")).json()
    by_name = {c["column"]["name"]: c for c in summary}
    assert list(by_name) == ["id", "city", "price"]
    assert by_name["id"]["proposals"] == [] and by_name["id"]["disagreements"] == []
    assert by_name["city"]["disagreements"] == []  # the same answer twice is not a dispute
    assert by_name["price"]["disagreements"] == ["value_type"]
    assert sorted(p["annotator_username"] for p in by_name["price"]["proposals"]) == ["ada", "bob"]


async def test_applying_a_proposal_writes_the_schema_of_the_dataset(client, ready, login, db: AsyncSession) -> None:
    task = await describe(client)
    await share(db, DATASET, "u2", "annotator")
    login("u2", "bob")
    proposal = {
        "role_label_id": label(task, "target"),
        "value_type": "amount",
        "formats": ["D+.DD"],
        "unit": "€",
        "description": "Price",
    }
    await client.put(column_url(task), json=proposal)
    assert (await client.post(f"{column_url(task)}/apply", json={"annotator": "u2"})).status_code == 403
    login("u1", "ada")
    assert (
        await client.post(f"{column_url(task)}/apply", json={"annotator": "u1"})
    ).status_code == 422  # ada said nothing
    assert (await client.post(f"{column_url(task, 'nope')}/apply", json={"annotator": "u2"})).status_code == 422
    applied = await client.post(f"{column_url(task)}/apply", json={"annotator": "u2"})
    assert applied.status_code == 200, applied.text
    assert (applied.json()["role"], applied.json()["value_type"], applied.json()["unit"]) == ("target", "amount", "€")
    schema = (await client.get(f"/api/datasets/{DATASET}/schema")).json()
    price = next(c for c in schema["columns"] if c["name"] == "price")
    assert (price["formats"], price["description"], price["role"]) == (["D+.DD"], "Price", "target")
    assert next(c for c in schema["columns"] if c["name"] == "city")["role"] is None  # only that column changed
