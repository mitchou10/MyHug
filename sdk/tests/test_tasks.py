import pytest

from myhug import errors
from tests.fake import FakePlatform
from tests.helpers import run

TASK_ID: str


async def open_task(driver, platform: FakePlatform):
    task = platform.annotation.add_task()
    return await run(driver, driver.client.tasks.get, task["id"]), task


def proposals(n: int, label: str = "pos") -> list[dict]:
    return [{"split": "train", "row_index": i, "label": label, "confidence": 0.9} for i in range(n)]


async def test_a_task_is_read_by_its_id_or_from_its_dataset(driver, platform) -> None:
    task, raw = await open_task(driver, platform)
    assert (task.info.name, task.info.type) == ("Sentiment", "classification")
    assert task.labels == {label["name"]: label["id"] for label in raw["labels"]}
    listed = await run(driver, driver.client.tasks.of, "ada/reviews")
    assert [t.id for t in listed] == [raw["id"]]
    with pytest.raises(errors.NotFound):
        await run(driver, driver.client.tasks.get, "00000000-0000-0000-0000-000000000000")


async def test_a_run_names_its_model_and_its_version(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    opened = await run(driver, task.start_run, "acme/sentiment", "v2", expected=3000, params={"threshold": 0.5})
    assert (opened.info.model, opened.info.version, opened.info.expected, opened.info.status) == (
        "acme/sentiment",
        "v2",
        3000,
        "running",
    )
    assert opened.info.params == {"threshold": 0.5}
    assert [r.id for r in await run(driver, task.runs)] == [opened.id]
    assert (await run(driver, task.run, opened.id)).id == opened.id


async def test_the_proposals_go_in_batches_and_a_label_is_given_by_its_name(driver, platform) -> None:
    task, raw = await open_task(driver, platform)
    opened = await run(driver, task.start_run, "acme/sentiment")
    sent = await run(driver, opened.send_proposals, proposals(2500), batch_size=1000)
    assert (sent.created, sent.replaced, sent.skipped, sent.rejected) == (2500, 0, 0, [])
    assert platform.annotation.batches == [1000, 1000, 500]
    stored = platform.annotation.proposals[opened.id][("train", 7)]
    assert stored["payload"] == {"label_id": raw["labels"][0]["id"]} and stored["confidence"] == 0.9
    refreshed = await run(driver, opened.refresh)
    assert refreshed.info.proposals == 2500


async def test_sending_again_replaces_and_does_not_double(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    opened = await run(driver, task.start_run, "m")
    await run(driver, opened.send_proposals, proposals(10))
    again = await run(driver, opened.send_proposals, proposals(10, "neg"))
    assert (again.created, again.replaced) == (0, 10)
    assert len(platform.annotation.proposals[opened.id]) == 10


async def test_an_invalid_proposal_is_told_by_its_place_and_the_others_are_kept(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    opened = await run(driver, task.start_run, "m")
    items = proposals(3)
    items[1] = {"split": "train", "row_index": 1, "payload": {"label_id": "00000000-0000-0000-0000-000000000000"}}
    sent = await run(driver, opened.send_proposals, items, batch_size=2)
    assert sent.created == 2 and sent.rejected == [(1, "This label is not in the task")]


async def test_a_proposal_that_is_wrong_in_its_shape_is_refused_before_anything_is_sent(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    opened = await run(driver, task.start_run, "m")
    with pytest.raises(ValueError, match="no label 'maybe'"):
        await run(driver, opened.send_proposals, [{"split": "train", "row_index": 0, "label": "maybe"}])
    with pytest.raises(ValueError, match="Not: colour"):
        await run(driver, opened.send_proposals, [{"split": "train", "row_index": 0, "colour": "red"}])
    with pytest.raises(ValueError, match="between 1 and 2000"):
        await run(driver, opened.send_proposals, proposals(1), batch_size=5000)
    assert platform.annotation.batches == []


async def test_a_run_that_is_stopped_takes_nothing_until_it_resumes(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    opened = await run(driver, task.start_run, "m")
    assert (await run(driver, opened.stop)).info.status == "stopped"
    with pytest.raises(errors.Conflict):
        await run(driver, opened.send_proposals, proposals(1))
    await run(driver, opened.resume)
    assert (await run(driver, opened.send_proposals, proposals(1))).created == 1
    assert (await run(driver, opened.finish)).info.status == "done"


async def test_a_run_is_deleted(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    opened = await run(driver, task.start_run, "m")
    await run(driver, opened.delete)
    assert await run(driver, task.runs) == []


async def test_what_people_decided_is_read_by_version_of_the_model(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    platform.annotation.stats = [
        {
            "model": "acme/sentiment",
            "version": "v1",
            "decided": 10,
            "accepted": 6,
            "edited": 3,
            "rejected": 1,
            "accept_rate": 0.6,
            "edit_rate": 0.3,
            "reject_rate": 0.1,
            "score": 0.75,
            "mean_edit_score": 0.4,
            "mean_decision_ms": 1200.0,
            "bands": [
                {"low": 0.8, "high": 1.0, "decided": 9, "accepted": 8, "edited": 1, "rejected": 0, "accept_rate": 0.89}
            ],
        },
    ]
    stats = await run(driver, task.stats)
    assert stats.mine_only is False
    assert [(m.version, m.decided, m.accepted, m.edited, m.rejected, m.score) for m in stats.models] == [
        ("v1", 10, 6, 3, 1, 0.75)
    ]


async def test_somebody_who_cannot_edit_cannot_open_a_run(driver, platform) -> None:
    task, raw = await open_task(driver, platform)
    raw["can_edit"] = False
    with pytest.raises(errors.PermissionDenied):
        await run(driver, task.start_run, "m")


async def test_a_task_is_given_to_a_preannotator(driver, platform) -> None:
    task, _ = await open_task(driver, platform)
    opened = await run(driver, task.give, "ada/mood", params={"margin": 0.2}, selection="sample", size=100, seed=7)
    assert opened.info.preannotator == "ada/mood" and opened.info.params == {"margin": 0.2}
    body = platform.annotation.runs[opened.id]
    assert body["selection"] == {"mode": "sample", "size": 100, "seed": 7}
