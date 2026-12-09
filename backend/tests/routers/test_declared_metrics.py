import httpx2

from app.auth.deps import get_current_user
from app.main import app
from tests.routers import test_dataset_files, test_model_evaluations
from tests.routers.test_model_evaluations import DATASET, URL, start
from tests.routers.test_models import MODELS, share

work = test_dataset_files.work
queue = test_model_evaluations.queue
VERSION = f"{MODELS}/ada/sentiment-fr/versions/1"


def declared(**changes) -> dict:
    return {"task": "classification", "metrics": {"accuracy": 0.91, "f1": 0.88}, **changes}


async def declare(client: httpx2.AsyncClient, **changes) -> dict:
    response = await client.post(f"{VERSION}/evaluations", json=declared(**changes))
    assert response.status_code == 201, response.text
    return response.json()


async def test_an_evaluation_made_elsewhere_is_kept_and_says_it_is_declared(client, login, db, work, queue) -> None:
    await start(client, login, db, work)
    made = await declare(client, dataset=DATASET, split="test", items=20, note="on my laptop")
    assert made["source"] == "declared" and made["status"] == "done"
    assert made["results"] == {"accuracy": 0.91, "f1": 0.88}
    assert made["dataset"] == DATASET and made["split"] == "test" and made["items"] == 20
    assert queue.evaluations == []  # nothing for a worker to compute
    assert [e["id"] for e in (await client.get(URL)).json()] == [made["id"]]
    assert (await client.get(f"{URL}/{made['id']}")).json()["source"] == "declared"


async def test_a_dataset_is_optional(client, login, db, work) -> None:
    await start(client, login, db, work)
    made = await declare(client)
    assert made["dataset"] is None and made["split"] is None


async def test_what_cannot_be_right_is_refused_with_the_right_ones(client, login, db, work) -> None:
    await start(client, login, db, work)
    wrong = await client.post(f"{VERSION}/evaluations", json=declared(metrics={"rmse": 1.0}))
    assert wrong.status_code == 422 and "accuracy" in wrong.text and "x_" in wrong.text
    for changes in (
        {"metrics": {}},
        {"metrics": {"accuracy": "high"}},
        {"metrics": {"accuracy": True}},
        {"task": "ner"},  # the model does not do it
        {"dataset": "ada/nothing"},
        {"dataset": DATASET, "split": "nope"},
        {"split": "test"},  # a split with no dataset
        {"shown": ["f1_macro"]},
        {"items": -1},
        {"source": "predictions"},
    ):
        response = await client.post(f"{VERSION}/evaluations", json=declared(**changes))
        assert response.status_code == 422, changes
    infinite = await client.post(
        f"{VERSION}/evaluations", content='{"task": "classification", "metrics": {"accuracy": Infinity}}',
        headers={"content-type": "application/json"},
    )  # fmt: skip
    assert infinite.status_code == 422
    assert (await client.post(f"{MODELS}/ada/sentiment-fr/versions/9/evaluations", json=declared())).status_code == 404


async def test_a_free_metric_starts_with_x_and_the_shown_ones_are_chosen(client, login, db, work) -> None:
    await start(client, login, db, work)
    made = await declare(client, metrics={"accuracy": 0.9, "x_latency_p95": 12.5}, shown=["accuracy"])
    login("u2", "bob")
    seen = (await client.get(f"{URL}/{made['id']}")).json()
    assert seen["results"] == {"accuracy": 0.9} and seen["hidden"] == 1


async def test_only_the_people_who_edit_declare(client, login, db, work) -> None:
    await start(client, login, db, work)
    await share(db, "ada/sentiment-fr", "u3", "reader")
    for user_id in ("u3", "u4"):
        login(user_id, "someone")
        assert (await client.post(f"{VERSION}/evaluations", json=declared())).status_code == 403
    app.dependency_overrides.pop(get_current_user, None)
    assert (await client.post(f"{VERSION}/evaluations", json=declared())).status_code == 401


async def test_a_deleted_dataset_keeps_the_evaluation(client, login, db, work) -> None:
    await start(client, login, db, work)
    made = await declare(client, dataset=DATASET, split="test")
    assert (await client.delete(f"/api/datasets/{DATASET}")).status_code == 204
    kept = (await client.get(f"{URL}/{made['id']}")).json()
    assert kept["dataset"] == DATASET and kept["results"]["accuracy"] == 0.91


async def test_a_version_has_one_headline_that_everybody_sees(client, login, db, work) -> None:
    await start(client, login, db, work)
    first = await declare(client, shown=["f1"])
    second = await declare(client, metrics={"accuracy": 0.95})
    assert (await client.get(VERSION)).json()["headline"] is None
    put = await client.put(f"{VERSION}/headline", json={"evaluation": first["id"], "metric": "accuracy"})
    assert put.status_code == 200 and put.json()["headline"] == "accuracy"
    assert "accuracy" in put.json()["shown"]  # what stands for the version is not hidden
    put = await client.put(f"{VERSION}/headline", json={"evaluation": second["id"], "metric": "accuracy"})
    assert put.status_code == 200
    login("u2", "bob")
    headline = (await client.get(VERSION)).json()["headline"]
    assert headline == {
        "evaluation": second["id"], "metric": "accuracy", "value": 0.95, "task": "classification", "source": "declared"
    }  # fmt: skip
    assert (await client.get(f"{URL}/{first['id']}")).json()["headline"] is None  # only one holds it
    login("u1", "ada")
    assert (await client.delete(f"{VERSION}/headline")).status_code == 204
    assert (await client.get(VERSION)).json()["headline"] is None


async def test_the_headline_is_a_metric_of_an_evaluation_of_that_version(client, login, db, work) -> None:
    await start(client, login, db, work)
    made = await declare(client)
    for body in (
        {"evaluation": made["id"], "metric": "auc"},  # not in the result
        {"evaluation": "00000000-0000-0000-0000-000000000000", "metric": "accuracy"},
    ):
        response = await client.put(f"{VERSION}/headline", json=body)
        assert response.status_code in (404, 422), body
    assert (
        await client.put(
            f"{MODELS}/ada/sentiment-fr/versions/9/headline", json={"evaluation": made["id"], "metric": "f1"}
        )
    ).status_code == 404
    await share(db, "ada/sentiment-fr", "u3", "reader")
    login("u3", "reader")
    assert (await client.put(f"{VERSION}/headline", json={"evaluation": made["id"], "metric": "f1"})).status_code == 403


async def test_deleting_the_evaluation_takes_the_headline_with_it(client, login, db, work) -> None:
    await start(client, login, db, work)
    made = await declare(client)
    await client.put(f"{VERSION}/headline", json={"evaluation": made["id"], "metric": "f1"})
    assert (await client.delete(f"{URL}/{made['id']}")).status_code == 204
    assert (await client.get(VERSION)).json()["headline"] is None
