import asyncio
import threading
import time

import httpx2
import pytest

from myhug import Failed, InvalidResult, Item, Param, Preannotator, PredictTask, aserve, serve
from tests.conftest import Driver
from tests.fake import FakePlatform

BASE = "/api/preannotators/ada/mood"


class Mood(Preannotator):
    name = "ada/mood"
    version = "1.2"
    task_types = ("classification",)
    max_batch = 2
    params = (Param("threshold", "number", default=0.5, min=0, max=1),)

    def predict(self, task, items):
        out = []
        for item in items:
            if "boom" in item.text:
                out.append(Failed("too strange"))
            else:
                out.append(task.label("pos" if "good" in item.text else "neg", confidence=0.9))
        return out


async def serve_it(driver: Driver, preannotator: Preannotator, **options) -> object:
    """`serve` for the blocking client (in a thread) or `aserve` for the asyncio one, the same options."""
    options = {"poll_every": 0.01, "signals": False, **options}
    if driver.mode == "sync":
        return await asyncio.to_thread(serve, preannotator, driver.client, **options)
    return await aserve(preannotator, driver.client, **options)


def task_of(platform: FakePlatform):
    return platform.annotation.add_task()


# ---- serving


async def test_it_registers_says_what_it_does_takes_the_batches_and_leaves(driver, platform) -> None:
    task = task_of(platform)
    texts = ["good film", "bad film", "boom", "so good", "meh"]
    platform.annotation.give(task, texts)
    served = await serve_it(driver, Mood(), max_batches=3)
    assert (served.batches, served.proposals, served.failures, served.lost) == (3, 4, 1, 0)
    entry = platform.annotation.registry["ada/mood"]
    assert entry["left"] is True  # it leaves when it stops
    assert entry["body"] == {
        "version": "1.2",
        "description": "",
        "task_types": ["classification"],
        "modalities": [],
        "languages": [],
        "max_batch": 2,
        "params": [{"name": "threshold", "type": "number", "description": "", "default": 0.5, "min": 0, "max": 1}],
        "shared": False,
        "interactive": False,
    }
    sent = platform.annotation.results
    assert [len(r["proposals"]) + len(r["failures"]) for r in sent] == [2, 2, 1]  # max_batch
    pos, neg = (next(x["id"] for x in task["labels"] if x["name"] == n) for n in ("pos", "neg"))
    first = sent[0]["proposals"]
    assert first == [
        {"split": "train", "row_index": 0, "payload": {"label_id": pos}, "confidence": 0.9},
        {"split": "train", "row_index": 1, "payload": {"label_id": neg}, "confidence": 0.9},
    ]
    assert sent[1]["failures"] == [{"split": "train", "row_index": 2, "message": "too strange"}]  # only that item
    assert len(sent[1]["proposals"]) == 1


async def test_what_a_run_asks_reaches_predict_with_the_defaults(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.params = {"threshold": 0.8}
    platform.annotation.give(task, ["a"])
    seen = []

    class Spy(Mood):
        def predict(self, task, items):
            seen.append((task.type, task.params, sorted(task.labels), [i.ref for i in items], items[0].text))
            return super().predict(task, items)

    await serve_it(driver, Spy(), max_batches=1)
    assert seen == [("classification", {"threshold": 0.8}, ["neg", "pos"], ["train:0"], "a")]


async def test_a_predict_that_raises_fails_its_batch_and_it_goes_on(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["one", "two", "three"])

    class Broken(Mood):
        calls = 0

        def predict(self, task, items):
            Broken.calls += 1
            if Broken.calls == 1:
                raise RuntimeError("out of memory")
            return super().predict(task, items)

    served = await serve_it(driver, Broken(), max_batches=2)
    first, second = platform.annotation.results
    assert [f["message"] for f in first["failures"]] == ["RuntimeError: out of memory"] * 2
    assert first["proposals"] == [] and len(second["proposals"]) == 1
    assert (served.proposals, served.failures) == (1, 2)


async def test_a_result_that_is_not_valid_fails_its_item_only(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["good", "fine"])

    class Wrong(Mood):
        def predict(self, task, items):
            return [task.label("pos"), {"label_id": "not-a-label"}]

    await serve_it(driver, Wrong(), max_batches=1)
    sent = platform.annotation.results[0]
    assert len(sent["proposals"]) == 1
    assert sent["failures"][0]["row_index"] == 1 and "label of the task" in sent["failures"][0]["message"]


async def test_not_one_result_for_each_item_fails_the_whole_batch(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["good", "fine"])

    class Short(Mood):
        def predict(self, task, items):
            return [task.label("pos")]

    await serve_it(driver, Short(), max_batches=1)
    sent = platform.annotation.results[0]
    assert sent["proposals"] == [] and len(sent["failures"]) == 2
    assert "one result for each item" in sent["failures"][0]["message"]


async def test_predict_may_be_a_coroutine(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["good"])

    class Later(Mood):
        async def predict(self, task, items):
            await asyncio.sleep(0)
            return [task.label("pos") for _ in items]

    served = await serve_it(driver, Later(), max_batches=1)
    assert served.proposals == 1


async def test_it_says_it_is_there_while_it_works(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["good"])

    class Slow(Mood):
        def predict(self, task, items):
            time.sleep(0.25)
            return super().predict(task, items)

    await serve_it(driver, Slow(), max_batches=1, heartbeat_every=0.02)
    assert platform.annotation.heartbeats >= 3


async def test_results_the_server_no_longer_wants_are_counted_and_it_goes_on(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["a", "b", "c", "d"])
    platform.say("POST", f"{BASE}/results", httpx2.Response(409, json={"detail": "This lease ended"}))
    served = await serve_it(driver, Mood(), max_batches=2)
    assert (served.lost, served.batches) == (1, 1)
    assert len(platform.annotation.results) == 1  # the second batch was received


async def test_a_server_that_is_busy_is_waited_for(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["good"])
    platform.say("POST", f"{BASE}/claim", httpx2.Response(503, json={"detail": "busy"}))
    served = await serve_it(driver, Mood(), max_batches=1)
    assert served.proposals == 1


async def test_a_preannotator_that_left_registers_again(driver, platform) -> None:
    task = task_of(platform)
    platform.annotation.give(task, ["good"])
    platform.say("POST", f"{BASE}/claim", httpx2.Response(409, json={"detail": "It left"}))
    served = await serve_it(driver, Mood(), max_batches=1)
    assert served.proposals == 1
    assert len(platform.api_calls("PUT", BASE)) == 2


async def test_a_wrong_token_is_not_waited_for(driver, platform) -> None:
    from myhug import errors

    platform.say("PUT", BASE, httpx2.Response(401, json={"detail": "Not allowed"}))
    with pytest.raises(errors.AuthenticationError):
        await serve_it(driver, Mood(), max_batches=1)


async def test_it_stops_cleanly_when_asked(driver, platform) -> None:
    task_of(platform)  # no work: it polls
    if driver.mode == "sync":
        stop = threading.Event()
        threading.Timer(0.1, stop.set).start()
    else:
        stop = asyncio.Event()
        asyncio.get_running_loop().call_later(0.1, stop.set)
    served = await serve_it(driver, Mood(), stop=stop)
    assert served.batches == 0 and platform.annotation.registry["ada/mood"]["left"] is True


# ---- what it says it is


def test_what_it_says_is_checked_before_anything_is_sent() -> None:
    class NoName(Mood):
        name = "mood"

    class NoTypes(Mood):
        task_types = ()

    class Unknown(Mood):
        task_types = ("classification", "teleport")

    class Big(Mood):
        max_batch = 5000

    for bad in (NoName, NoTypes, Unknown, Big):
        with pytest.raises(ValueError):
            bad().registration()
    with pytest.raises(ValueError, match="parameter"):
        Param("x", "colour").body()


# ---- trying it without the server


def test_a_dry_run_gives_the_results_and_tells_what_is_wrong() -> None:
    mood = Mood()
    task = mood.task("classification", ["pos", "neg"])
    got = mood.dry_run(task, ["so good", "dull"])
    assert [r.payload["label_id"] for r in got] == ["label:pos", "label:neg"]
    assert task.params == {"threshold": 0.5}  # the defaults are filled in

    class Wrong(Mood):
        def predict(self, task, items):
            return [{"label_id": "x"}, task.label("pos", confidence=2), {"nonsense": 1}]

    with pytest.raises(InvalidResult) as caught:
        Wrong().dry_run(task, ["a", "b", "c"])
    message = str(caught.value)
    assert "trial:0" in message and "trial:1" in message and "trial:2" in message and "between 0 and 1" in message
    with pytest.raises(ValueError, match="answers classification"):
        mood.dry_run(PredictTask("ner", ["x"]), ["a"])
    with pytest.raises(ValueError, match="no label"):
        task.label("nothing")


def test_rows_of_a_table_are_read_by_the_name_of_their_column() -> None:
    class Cells(Preannotator):
        name = "ada/cells"
        task_types = ("cell_review", "row_label")

        def predict(self, task, items):
            return [task.cells([("price", "outlier", "12")]) for _ in items]

    task = PredictTask("cell_review", ["outlier"])
    item = Item.sample({"price": 500, "name": "x"})
    assert item.row == {"price": 500, "name": "x"} and item.columns == ("price", "name")
    assert Cells().dry_run(task, [{"price": 500}])[0].payload == {
        "cells": [{"column": "price", "issue_label_id": "label:outlier", "corrected_value": "12"}]
    }
    with pytest.raises(InvalidResult, match="no column"):
        Cells().dry_run(task, [Item(ref="r", columns=("cost",), values=(500,))])


def test_the_helpers_build_the_payload_of_each_kind_of_answer() -> None:
    ner = PredictTask("ner", ["word", "size"])
    got = ner.entities([(0, 5, "word"), (6, 8, "size", 12), {"start": 9, "end": 12, "label": "word", "reason": "r"}])
    assert got.payload == {
        "spans": [
            {"start": 0, "end": 5, "label_id": "label:word"},
            {"start": 6, "end": 8, "label_id": "label:size", "value": "12"},
            {"start": 9, "end": 12, "label_id": "label:word", "reason": "r"},
        ]
    }

    class Finder(Preannotator):
        name = "ada/f"
        task_types = ("ner", "qa", "regression")

        def predict(self, task, items):
            return [task.entities([(0, 4, "word")]) for _ in items]

    assert Finder().dry_run(ner, ["four"])[0].ok
    with pytest.raises(InvalidResult, match="ends after the text"):
        Finder().dry_run(ner, ["abc"])  # the passage 0-4 is longer than the text
    qa = PredictTask("qa")
    assert qa.answers([{"question": "Who?", "answer_span": (0, 3), "sources": [(0, 3)]}]).payload == {
        "pairs": [{"question": "Who?", "answer_span": {"start": 0, "end": 3}, "sources": [{"start": 0, "end": 3}]}]
    }
    number = PredictTask("regression")
    assert number.value(4.5, confidence=0.5).payload == {"value": 4.5}
    from myhug._preannotator import check

    assert check(number, Item("r"), number.value(float("nan"))) is not None
    assert check(number, Item("r"), number.value(True)) is not None  # a bool is not a number
