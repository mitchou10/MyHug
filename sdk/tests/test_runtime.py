import asyncio
import json
import threading
from typing import Any

import pytest

from myhug import InvalidAnswer, ModelRuntime, aserve_model, serve_model
from tests.conftest import Driver

CONTRACT = {
    "input": [{"name": "text", "kind": "text"}],
    "output": {"labels": ["pos", "neg"]},
    "params": [{"name": "threshold", "type": "number", "default": 0.5}],
}


class Mood(ModelRuntime):
    name = "ada/mood"
    runtime_name = "box"
    versions = (1, "latest")
    max_calls = 4
    code_version = "0.1"

    def __init__(self) -> None:
        self.seen: list[tuple[int, Any, dict]] = []
        self.loaded: list[tuple[int, str]] = []

    def predict(self, version, inputs, params):
        self.seen.append((version, inputs, params))
        if inputs["text"] == "boom":
            raise RuntimeError("no luck")
        if inputs["text"] == "bad":
            return {"nan": float("nan")}
        return "pos" if "good" in inputs["text"] else "neg"


class Weights(Mood):
    def load(self, version, directory):
        self.loaded.append((version, (directory / "w.bin").read_text()))

    def predict(self, version, inputs, params):
        return dict(self.loaded)[version]


async def serve_it(driver: Driver, runtime: ModelRuntime, **options):
    options: dict[str, Any] = {"signals": False, "max_answers": 1, **options}
    if driver.mode == "sync":
        return await asyncio.to_thread(serve_model, runtime, driver.client, **options)  # ty: ignore[invalid-argument-type]
    return await aserve_model(runtime, driver.client, **options)  # ty: ignore[invalid-argument-type]


async def test_it_registers_answers_and_leaves(driver, platform) -> None:
    a = platform.runtimes.give(1, {"text": "so good"}, threshold=0.7)
    b = platform.runtimes.give(2, {"text": "so bad"})
    runtime = Mood()
    served = await serve_it(driver, runtime, max_answers=2)
    assert (served.done, served.failed, served.lost) == (2, 0, 0) and sorted(served.versions) == [1, 2]
    entry = platform.runtimes.registry["ada/mood/box"]
    assert entry["left"] is True
    assert (entry["body"]["versions"], entry["body"]["max_calls"], entry["body"]["code_version"]) == (
        [1, "latest"],
        4,
        "0.1",
    )
    assert entry["body"]["hardware"]["kind"] in ("cpu", "gpu")
    assert platform.runtimes.calls[a]["answer"] == "pos" and platform.runtimes.calls[b]["answer"] == "neg"
    assert sorted(runtime.seen, key=lambda s: s[0]) == [
        (1, {"text": "so good"}, {"threshold": 0.7}),
        (2, {"text": "so bad"}, {}),
    ]


async def test_a_call_that_raises_fails_with_its_reason_and_the_others_go_on(driver, platform) -> None:
    boom = platform.runtimes.give(1, {"text": "boom"})
    nan = platform.runtimes.give(1, {"text": "bad"})
    fine = platform.runtimes.give(1, {"text": "good"})
    served = await serve_it(driver, Mood(), max_answers=3)
    assert (served.done, served.failed) == (1, 2)
    assert platform.runtimes.calls[boom]["failure"] == "RuntimeError: no luck"
    assert "not JSON" in platform.runtimes.calls[nan]["failure"]
    assert platform.runtimes.calls[fine]["answer"] == "pos"


async def test_an_answer_the_platform_refuses_counts_as_failed(driver, platform) -> None:
    platform.runtimes.refuse_answer = "The answer is one of the labels"
    platform.runtimes.give(1, {"text": "good"})
    served = await serve_it(driver, Mood())
    assert (served.done, served.failed, served.lost) == (0, 1, 0)


async def test_a_call_taken_back_is_lost_not_failed(driver, platform) -> None:
    call = platform.runtimes.give(1, {"text": "good"})
    platform.runtimes.lost.add(call)
    served = await serve_it(driver, Mood())
    assert (served.done, served.failed, served.lost) == (0, 0, 1)


async def test_the_files_of_a_version_are_downloaded_and_loaded_once(driver, platform) -> None:
    platform.catalog.add("models", "ada/mood", {"w.bin": b"pos"})
    for _ in range(3):
        platform.runtimes.give(1, {"text": "x"})
    runtime = Weights()
    served = await serve_it(driver, runtime, max_answers=3)
    assert served.done == 3 and runtime.loaded == [(1, "pos")]
    assert [c["answer"] for c in platform.runtimes.calls.values()] == ["pos"] * 3


async def test_a_runtime_that_left_registers_again(driver, platform) -> None:
    platform.runtimes.give(1, {"text": "good"})
    runtime = Mood()
    original = platform.runtimes.handle
    state = {"told": False}

    def leave_once(request, body):
        if request.url.path.endswith("/calls/claim") and not state["told"]:
            state["told"] = True
            platform.runtimes.registry["ada/mood/box"]["left"] = True
        return original(request, body)

    platform.runtimes.handle = leave_once
    served = await serve_it(driver, runtime)
    assert served.done == 1


async def test_it_stops_when_it_is_told_to(driver, platform) -> None:
    if driver.mode == "sync":
        stop = threading.Event()
        task = asyncio.to_thread(serve_model, Mood(), driver.client, signals=False, stop=stop)
    else:
        stop = asyncio.Event()
        task = aserve_model(Mood(), driver.client, signals=False, stop=stop)
    running = asyncio.ensure_future(task)
    await asyncio.sleep(0.2)
    stop.set()
    served = await asyncio.wait_for(running, 5)
    assert served.done == 0 and platform.runtimes.registry["ada/mood/box"]["left"] is True


# ---- the contract of the program, and dry_run


def test_a_name_that_is_not_owner_slash_name_is_refused_before_anything_is_sent() -> None:
    class Bad(ModelRuntime):
        name = "mood"

    with pytest.raises(ValueError, match="owner/name"):
        Bad().registration()


@pytest.mark.parametrize("versions", [(), (0,), ("v1",), (True,)])
def test_versions_are_numbers_or_latest(versions) -> None:
    class Bad(Mood):
        pass

    Bad.versions = versions
    with pytest.raises(ValueError, match="versions"):
        Bad().registration()


def test_dry_run_makes_an_example_of_the_contract_and_checks_the_answer() -> None:
    runtime = Mood()
    assert runtime.dry_run(contract=CONTRACT) == "neg"
    assert runtime.seen == [(1, {"text": "an example"}, {"threshold": 0.5})]
    assert runtime.dry_run(2, "so good", contract=CONTRACT) == "pos"  # a single field takes the value alone


def test_dry_run_tells_every_problem_of_an_answer() -> None:
    class Wrong(Mood):
        def predict(self, version, inputs, params):
            return {"label": "maybe"}

    contract = {
        "input": [{"name": "text", "kind": "text"}],
        "output": {"fields": [{"name": "label", "kind": "number"}, {"name": "score", "kind": "number"}]},
    }
    with pytest.raises(InvalidAnswer) as error:
        Wrong().dry_run(contract=contract)
    assert error.value.problems == ["label must be a finite number", "score is missing"]
    with pytest.raises(InvalidAnswer, match="one of the labels"):
        Wrong().dry_run(contract=CONTRACT)


def test_dry_run_refuses_an_input_that_does_not_follow_the_contract() -> None:
    with pytest.raises(InvalidAnswer, match="text must be a text"):
        Mood().dry_run(inputs={"text": 3}, contract=CONTRACT)


def test_dry_run_of_a_program_that_loads_files_needs_a_directory(tmp_path) -> None:
    (tmp_path / "w.bin").write_text("pos")
    runtime = Weights()
    with pytest.raises(ValueError, match="directory"):
        runtime.dry_run(contract=CONTRACT)
    assert runtime.dry_run(1, directory=tmp_path, contract=CONTRACT) == "pos"


def test_the_answer_must_be_json() -> None:
    class Odd(Mood):
        def predict(self, version, inputs, params):
            return {1, 2}

    with pytest.raises(InvalidAnswer, match="not JSON"):
        Odd().dry_run()


def test_a_coroutine_predict_is_awaited() -> None:
    class Later(Mood):
        async def predict(self, version, inputs, params):
            return json.loads('"pos"')

    assert Later().dry_run() == "pos"
