import pytest

from myhug import Declared, Param, Trained, errors
from myhug._publish import Preview, Published
from tests.fake import FakePlatform
from tests.helpers import get, run

CONTRACT = {
    "input": {"text": "text"},
    "output": {"task": "classification", "labels": ["pos", "neg"]},
    "params": [Param("threshold", float, default=0.5)],
}


async def open_model(driver, platform: FakePlatform):
    platform.catalog.add("datasets", "ada/reviews", {"train.csv": b"a,b\n1,2\n"})
    platform.catalog.add("models", "ada/mood")
    return await get(driver, "models", "ada/mood")


def folder(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "weights.bin").write_bytes(b"0123456789")
    (out / "config.json").write_bytes(b"{}")
    return out


async def test_one_call_sends_the_files_and_what_the_version_says_of_itself(driver, platform, tmp_path) -> None:
    model = await open_model(driver, platform)
    done = await run(
        driver,
        model.publish,
        files=folder(tmp_path),
        version="1.2.0",
        hyperparameters={"lr": 3e-5, "epochs": 4},
        trained_on=[Trained("ada/reviews", version=1, split="train", rows=8000)],
        metrics=[Declared("ada/reviews", version=1, split="test", accuracy=0.91, f1=0.88)],
        wait=False,
        **CONTRACT,
    )
    assert isinstance(done, Published) and done.created
    sent = platform.announced[-1]
    assert sent["label"] == "1.2.0" and sent["hyperparameters"] == {"lr": 3e-5, "epochs": 4}
    assert sent["trained_on"] == [
        {"dataset": "ada/reviews", "version": 1, "split": "train", "rows": 8000, "role": "train"}
    ]
    assert sent["contract"]["input"] == [{"name": "text", "kind": "text"}]
    assert sent["contract"]["params"] == [{"name": "threshold", "type": "number", "description": "", "default": 0.5}]
    assert platform.catalog.registered == [
        {"task": "classification", "metrics": {"accuracy": 0.91, "f1": 0.88}, "dataset": "ada/reviews",
         "dataset_version": 1, "split": "test"}
    ]  # fmt: skip
    assert [e.source.value for e in done.evaluations] == ["declared"]


async def test_every_problem_is_told_at_once_and_nothing_is_sent(driver, platform, tmp_path) -> None:
    model = await open_model(driver, platform)
    with pytest.raises(errors.InvalidPublish) as caught:
        await run(
            driver,
            model.publish,
            files=tmp_path / "nowhere",
            input={"text": "smell"},
            output={"task": "ner"},
            hyperparameters={"x": [1]},
            trained_on=[Trained("ada/reviews", version=9), "ada/ghost"],
            metrics=[Declared(accuracy=0.9, rmse=1.0), Declared("ada/reviews", accuracy=float("nan"))],
        )
    said = "\n".join(caught.value.problems)
    for part in ("neither a file nor a folder", "contract.input", "the model does classification, not ner",
                 "hyperparameters.x", "ada/reviews has no version 9", "No dataset ada/ghost",
                 "rmse is not a metric of classification", "metrics[1]"):  # fmt: skip
        assert part in said, part
    assert platform.announced == [] and platform.catalog.registered == []


async def test_dry_run_checks_and_sends_nothing(driver, platform, tmp_path) -> None:
    model = await open_model(driver, platform)
    seen = await run(
        driver, model.publish, files=folder(tmp_path), version="1", metrics=[Declared(accuracy=0.9)], dry_run=True
    )
    assert isinstance(seen, Preview) and sorted(seen.files) == ["config.json", "weights.bin"]
    assert seen.size_bytes == 12 and seen.evaluations == 1 and seen.exists is False
    assert platform.announced == [] and platform.catalog.registered == []
    with pytest.raises(errors.InvalidPublish, match="A version needs files or a reference to code"):
        await run(driver, model.publish, dry_run=True)


async def test_the_same_call_twice_makes_one_version(driver, platform, tmp_path) -> None:
    model = await open_model(driver, platform)
    args = {"files": folder(tmp_path), "version": "1.0.0", "metrics": [Declared(accuracy=0.9)], "wait": False}
    first = await run(driver, model.publish, **args)
    second = await run(driver, model.publish, **args)
    assert first.created and not second.created
    assert second.version.number == first.version.number
    assert len(platform.announced) == 1 and len(platform.catalog.registered) == 1  # nothing was made twice
    more = await run(driver, model.publish, **{**args, "metrics": [Declared(accuracy=0.9), Declared(f1=0.5)]})
    assert len(platform.catalog.registered) == 2 and len(more.evaluations) == 2  # only what was missing


async def test_a_version_that_is_only_code_says_what_it_is_too(driver, platform) -> None:
    model = await open_model(driver, platform)
    done = await run(
        driver, model.publish, code={"url": "https://github.com/o/r", "ref": "v1"}, version="rc1", wait=False,
        hyperparameters={"seed": 1},
    )  # fmt: skip
    assert done.created and done.version.number == 1
    entity = platform.catalog.entities[("models", "ada/mood")]
    assert entity.versions[-1]["label"] == "rc1" and entity.versions[-1]["hyperparameters"] == {"seed": 1}


async def test_a_model_is_got_or_created(driver, platform) -> None:
    platform.catalog.add("models", "ada/there")
    found = await run(driver, driver.client.models.get_or_create, "ada/there", tasks=["ner"], inputs=["text"])
    assert found.address == "ada/there" and platform.catalog.created == []
    made = await run(driver, driver.client.models.get_or_create, "ada/new", tasks=["ner"], inputs=["text"])
    assert made.address == "ada/new" and platform.catalog.created[0]["tasks"] == ["ner"]


def test_a_link_to_a_dataset_can_name_the_annotation_it_learnt_from() -> None:
    from myhug._publish import Trained

    assert Trained("ada/reviews", version=1, annotation="sentiment").body() == {
        "dataset": "ada/reviews",
        "version": 1,
        "annotation": "sentiment",
        "role": "train",
    }
