"""The datasets a version was trained on: links the platform checks and follows, that a stranger cannot learn a private
dataset from."""

from tests.routers.test_annotations import make as make_task
from tests.routers.test_dataset_files import work as work
from tests.routers.test_model_contract import push_with
from tests.routers.test_model_versions import ADDRESS, CODE
from tests.routers.test_models import create
from tests.routers.test_preannotations import ready as ready

__all__ = ["ready", "work"]

DATASET = "ada/movie-reviews"
LINK = {"dataset": DATASET, "version": 1, "split": "train", "rows": 5, "role": "train"}


async def test_the_links_are_kept_and_the_model_lists_the_datasets_of_its_versions(client, ready, login, store) -> None:
    await create(client)
    made = await push_with(client, store, trained_on=[LINK, {"dataset": DATASET, "version": 1, "role": "validation"}])
    assert made["trained_on"][0] == {
        "dataset": DATASET,
        "private": True,
        "version": 1,
        "split": "train",
        "task": None,
        "annotation": None,
        "rows": 5,
        "role": "train",
    }
    assert [link["role"] for link in made["trained_on"]] == ["train", "validation"]
    assert (await client.get(ADDRESS)).json()["trained_on"] == [DATASET]  # worked out, once
    page = (await client.get("/api/models")).json()
    assert page["items"][0]["trained_on"] == [DATASET]
    only_code = await client.post(f"{ADDRESS}/versions", json={"code": CODE, "trained_on": [LINK]})
    assert only_code.status_code == 201 and only_code.json()["trained_on"][0]["dataset"] == DATASET


async def test_a_dataset_that_is_not_there_or_a_version_that_is_not_there_is_refused(
    client, ready, login, store
) -> None:
    await create(client)
    for link in (
        {"dataset": "ada/nothing"},
        {"dataset": DATASET, "version": 9},
        {"dataset": "not an address"},
        {"dataset": DATASET, "role": "cooking"},
        {"dataset": DATASET, "rows": -1},
    ):
        refused = await client.post(
            f"{ADDRESS}/uploads", json={"files": [{"path": "w.bin", "size": 10}], "trained_on": [link]}
        )
        assert refused.status_code == 422, (link, refused.text)
    # one that cannot be read looks like one that is not there
    login("u2", "bob")
    await create(client, name="mine")
    hidden = await client.post(
        "/api/models/bob/mine/uploads", json={"files": [{"path": "w.bin", "size": 10}], "trained_on": [LINK]}
    )
    assert hidden.status_code == 422 and "cannot read it" in hidden.json()["detail"]


async def test_a_private_dataset_is_only_a_private_dataset_to_those_who_cannot_read_it(
    client, ready, login, store, db
) -> None:
    from tests.routers.test_datasets import share

    await create(client)
    await push_with(client, store, trained_on=[LINK])
    login("u2", "bob")
    seen = (await client.get(f"{ADDRESS}/versions/1")).json()["trained_on"]
    assert seen == [
        {
            "dataset": None,
            "private": True,
            "version": 1,
            "split": "train",
            "task": None,
            "annotation": None,
            "rows": 5,
            "role": "train",
        }
    ]
    assert (await client.get(ADDRESS)).json()["trained_on"] == []  # not named on the model either
    assert DATASET not in (await client.get("/api/models")).text
    assert (await client.get(f"/api/datasets/{DATASET}/models")).status_code == 404  # and it does not exist for him
    await share(db, DATASET, "u2", "reader")
    assert (await client.get(f"{ADDRESS}/versions/1")).json()["trained_on"][0]["dataset"] == DATASET
    assert (await client.get(ADDRESS)).json()["trained_on"] == [DATASET]


async def test_the_link_outlives_the_dataset_and_a_private_one_stays_unnamed(client, ready, login, store) -> None:
    await create(client)
    await push_with(client, store, trained_on=[LINK])
    assert (await client.patch(f"/api/datasets/{DATASET}", json={"visibility": "public"})).status_code == 200
    await push_with(client, store, trained_on=[{"dataset": DATASET, "version": 1}])  # linked while it was public
    assert (await client.delete(f"/api/datasets/{DATASET}")).status_code == 204
    login("u2", "bob")
    first = (await client.get(f"{ADDRESS}/versions/1")).json()["trained_on"][0]
    second = (await client.get(f"{ADDRESS}/versions/2")).json()["trained_on"][0]
    assert first["dataset"] is None and first["private"] is True  # it was private when it was linked: still not told
    assert second["dataset"] == DATASET and second["private"] is False  # it was public: the address stays
    assert (await client.get(ADDRESS)).json()["trained_on"] == [DATASET]  # only the public link names it


async def test_a_dataset_says_which_models_were_trained_on_it_for_those_who_may_see_them(
    client, ready, login, store, db
) -> None:
    from tests.routers.test_datasets import share

    await create(client)
    await push_with(client, store, trained_on=[LINK], label="1.0")
    await create(client, name="hidden", visibility="private")
    await client.post(
        "/api/models/ada/hidden/uploads", json={"files": [{"path": "w.bin", "size": 10}], "trained_on": [LINK]}
    )
    made = await push_with_model(client, store, "hidden")
    assert made["number"] == 1
    listed = (await client.get(f"/api/datasets/{DATASET}/models")).json()
    assert {(m["model"], m["version"]) for m in listed} == {("ada/sentiment-fr", 1), ("ada/hidden", 1)}
    assert next(m for m in listed if m["model"] == "ada/sentiment-fr")["label"] == "1.0"
    await share(db, DATASET, "u2", "reader")
    login("u2", "bob")
    for_bob = (await client.get(f"/api/datasets/{DATASET}/models")).json()
    assert [m["model"] for m in for_bob] == ["ada/sentiment-fr"]  # the private model is not his to know


async def push_with_model(client, store, name: str) -> dict:
    from tests.routers.test_model_versions import send_parts

    response = await client.post(
        f"/api/models/ada/{name}/uploads", json={"files": [{"path": "w.bin", "size": 10}], "trained_on": [LINK]}
    )
    assert response.status_code == 201, response.text
    await send_parts(client, store, response.json(), {"w.bin": b"w" * 10})
    done = await client.post(f"/api/model-uploads/{response.json()['id']}/complete")
    assert done.status_code == 200, done.text
    return done.json()


async def test_a_version_says_which_annotation_it_was_trained_on_and_the_dataset_finds_it(
    client, ready, login, store
) -> None:
    await create(client)
    task = await make_task(client)
    made = await push_with(client, store, trained_on=[{**LINK, "annotation": task["name"]}])
    assert made["trained_on"][0]["annotation"] == "sentiment"
    assert made["trained_on"][0]["task"] == "classification"  # the kind comes from the annotation
    other = await push_with(client, store, trained_on=[LINK])
    assert other["trained_on"][0]["annotation"] is None
    everything = (await client.get(f"/api/datasets/{DATASET}/models")).json()
    assert len(everything) == 2
    only = (await client.get(f"/api/datasets/{DATASET}/models", params={"annotation": "sentiment"})).json()
    assert [(m["model"], m["version"], m["annotation"]) for m in only] == [
        ("ada/sentiment-fr", made["number"], "sentiment")
    ]
    assert (await client.get(f"/api/datasets/{DATASET}/models", params={"annotation": "nothing"})).json() == []


async def test_an_annotation_that_is_not_there_or_not_of_that_kind_is_refused(client, ready, login, store) -> None:
    await create(client)
    await make_task(client)
    for link, said in (
        ({**LINK, "annotation": "nothing"}, "has no annotation"),
        ({**LINK, "annotation": "sentiment", "task": "ner"}, "is a classification, not a ner"),
    ):
        refused = await client.post(
            f"{ADDRESS}/uploads", json={"files": [{"path": "w.bin", "size": 10}], "trained_on": [link]}
        )
        assert refused.status_code == 422 and said in refused.text, (link, refused.text)
