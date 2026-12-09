"""What a version says of itself: what it takes, what it gives, what can be set, its label and what it was made with."""

from tests.routers.test_model_versions import ADDRESS, CODE, WEIGHTS, announce, send_parts, start

CONTRACT = {
    "input": [{"name": "text", "kind": "text", "note": "French"}],
    "output": {"task": "classification", "labels": ["pos", "neg"]},
    "params": [{"name": "threshold", "type": "number", "default": 0.5, "min": 0, "max": 1}],
}


async def push_with(client, store, **extra) -> dict:
    """A version made of one file, with what the author says of it."""
    response = await announce(client, ("weights.bin", len(WEIGHTS)), **extra)
    assert response.status_code == 201, response.text
    await send_parts(client, store, response.json(), {"weights.bin": WEIGHTS})
    done = await client.post(f"/api/model-uploads/{response.json()['id']}/complete")
    assert done.status_code == 200, done.text
    return done.json()


async def test_a_version_keeps_its_contract_its_label_and_what_it_was_made_with(client, login, store) -> None:
    await start(client, login, tasks=["classification"])
    made = await push_with(
        client, store, contract=CONTRACT, label="1.2.0", hyperparameters={"lr": 3e-5, "epochs": 4, "fp16": True}
    )
    assert made["label"] == "1.2.0" and made["hyperparameters"] == {"lr": 3e-5, "epochs": 4, "fp16": True}
    got = (await client.get(f"{ADDRESS}/versions/1")).json()  # the single place of the contract
    assert got["contract"]["input"] == [
        {"name": "text", "kind": "text", "shape": None, "columns": None, "note": "French"}
    ]
    assert got["contract"]["output"]["task"] == "classification" and got["contract"]["output"]["labels"] == [
        "pos",
        "neg",
    ]
    assert got["contract"]["params"][0]["name"] == "threshold" and got["contract"]["params"][0]["max"] == 1
    assert [v["label"] for v in (await client.get(f"{ADDRESS}/versions")).json()] == ["1.2.0"]


async def test_a_version_that_says_nothing_has_no_contract(client, login, store) -> None:
    await start(client, login)
    made = await push_with(client, store)
    assert (made["contract"], made["label"], made["hyperparameters"]) == (None, None, None)


async def test_a_table_has_columns_and_a_shape_may_vary(client, login) -> None:
    await start(client, login, tasks=["regression"])
    contract = {
        "input": [
            {"name": "row", "kind": "table", "columns": [{"name": "size", "type": "number"}, {"name": "city"}]},
            {"name": "photo", "kind": "image", "shape": [None, 224, 224, 3]},
        ],
        "output": {"task": "regression", "value": {"name": "price", "kind": "number", "note": "euros"}},
    }
    made = await client.post(f"{ADDRESS}/versions", json={"code": CODE, "contract": contract})
    assert made.status_code == 201, made.text
    got = made.json()["contract"]
    assert [c["type"] for c in got["input"][0]["columns"]] == ["number", "text"]
    assert got["input"][1]["shape"] == [None, 224, 224, 3] and got["output"]["value"]["note"] == "euros"


async def test_a_contract_that_breaks_a_rule_is_refused_before_anything_is_sent(client, login) -> None:
    await start(client, login, tasks=["classification"])
    cases = {
        "an unknown kind": {"input": [{"name": "x", "kind": "hologram"}]},
        "an unknown task": {"output": {"task": "telepathy"}},
        "a task the model does not do": {"output": {"task": "ner"}},
        "labels that repeat": {"output": {"task": "classification", "labels": ["a", "a"]}},
        "columns on something that is not a table": {
            "input": [{"name": "x", "kind": "text", "columns": [{"name": "a"}]}]
        },
        "a field twice": {"input": [{"name": "x", "kind": "text"}, {"name": "x", "kind": "image"}]},
        "a dimension that is 0": {"input": [{"name": "x", "kind": "image", "shape": [0, 3]}]},
        "a parameter above its bounds": {"params": [{"name": "t", "type": "number", "default": 5, "min": 0, "max": 1}]},
        "a parameter twice": {"params": [{"name": "t", "type": "string"}, {"name": "t", "type": "string"}]},
    }
    for what, contract in cases.items():
        refused = await announce(client, ("weights.bin", 10), contract=contract)
        assert refused.status_code == 422, (what, refused.text)
    unknown = await announce(client, ("weights.bin", 10), contract={"output": {"task": "telepathy"}})
    assert "classification" in str(unknown.json()) or "known" in str(unknown.json())  # the list of the known ones


async def test_a_label_is_free_in_the_model_and_is_not_a_number(client, login, store) -> None:
    await start(client, login)
    await push_with(client, store, label="rc1")
    taken = await announce(client, ("weights.bin", 10), label="rc1")
    assert taken.status_code == 409
    for bad in ("12", "a b", "", "x" * 51):
        assert (await announce(client, ("weights.bin", 10), label=bad)).status_code == 422, bad
    assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE, "label": "rc1"})).status_code == 409
    assert (await client.post(f"{ADDRESS}/versions", json={"code": CODE, "label": "rc2"})).status_code == 201


async def test_the_hyperparameters_are_scalars_and_bounded(client, login) -> None:
    await start(client, login)
    nested = await announce(client, ("weights.bin", 10), hyperparameters={"layers": [1, 2]})
    assert nested.status_code == 422
    many = await announce(client, ("weights.bin", 10), hyperparameters={f"k{i}": i for i in range(101)})
    assert many.status_code == 422
    long = await announce(client, ("weights.bin", 10), hyperparameters={f"k{i}": "x" * 200 for i in range(60)})
    assert long.status_code == 422


async def test_a_version_is_frozen_with_its_contract(client, login, store) -> None:
    await start(client, login, tasks=["classification"])
    await push_with(client, store, contract=CONTRACT)
    changed = await client.patch(f"{ADDRESS}/versions/1", json={"contract": {}})
    assert changed.status_code in (404, 405)  # there is no way to change it: a new contract is a new version
    second = await push_with(
        client, store, contract={**CONTRACT, "output": {"task": "classification", "labels": ["x"]}}
    )
    assert second["contract"]["output"]["labels"] == ["x"]
    assert (await client.get(f"{ADDRESS}/versions/1")).json()["contract"]["output"]["labels"] == ["pos", "neg"]
