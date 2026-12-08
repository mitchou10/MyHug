import pytest

from tests.routers.test_annotations import DATASET, answer_url, label, make, ready
from tests.routers.test_dataset_files import work as work
from tests.routers.test_datasets import share
from tests.routers.test_regions import make as make_timed
from tests.routers.test_regions import put as put_regions
from tests.routers.test_regions import region
from tests.routers.test_timed_annotation import sounds as sounds

__all__ = ["ready", "sounds", "work"]


async def answer(client, task: dict, row: int, name: str | None = None, **body) -> None:
    if name is not None:
        body["label_id"] = label(task, name)
    response = await client.put(answer_url(task, row=row), json={"status": "submitted", **body})
    assert response.status_code == 200, response.text


async def team(db, login) -> None:
    await share(db, DATASET, "u2", "annotator")
    await share(db, DATASET, "u3", "annotator")


def url(task: dict, what: str, **query) -> str:
    return f"/api/tasks/{task['id']}/{what}" + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")


async def test_a_label_is_compared_between_annotators_and_the_divided_rows_are_listed(client, ready, db, login) -> None:
    await team(db, login)
    task = await make(client)
    for who, picks in (("u1", ("pos", "pos", "neg")), ("u2", ("pos", "neg", "neg")), ("u3", ("pos", "neg", "pos"))):
        login(who, who)
        for row, name in enumerate(picks):
            await answer(client, task, row, name)
    login("u1", "u1")
    got = (await client.get(url(task, "agreement"))).json()
    assert got["measure"] == "krippendorff_alpha"
    assert (got["rows_answered"], got["rows_compared"], got["rows_disagreeing"], got["annotators"]) == (3, 3, 2, 3)
    assert 0 < got["value"] < 1
    assert got["threshold"] is None
    listed = (await client.get(url(task, "disagreements"))).json()
    assert listed["total"] == 2
    first = listed["items"][0]
    assert (first["split"], first["row_index"]) in (("train", 1), ("train", 2))  # two against one, in both
    assert first["agreement"] == pytest.approx(1 / 3)
    assert first["consensus"]["answers"] == 3
    assert sorted(v["count"] for v in first["consensus"]["votes"]) == [1, 2]
    assert sorted(r["annotator"] for r in first["answers"]) == ["u1", "u2", "u3"]
    assert {r["answer"]["label_id"] for r in first["answers"]} == {label(task, "pos"), label(task, "neg")}
    row_1 = next(i for i in listed["items"] if i["row_index"] == 1)
    assert row_1["consensus"]["label_id"] == label(task, "neg")  # u2 and u3
    paged = (await client.get(url(task, "disagreements", offset=1, limit=1))).json()
    assert paged["total"] == 2 and len(paged["items"]) == 1


async def test_drafts_and_a_single_annotator_say_nothing_to_compare(client, ready, db, login) -> None:
    await team(db, login)
    task = await make(client)
    await answer(client, task, 0, "pos")
    login("u2", "u2")
    draft = await client.put(answer_url(task, row=0), json={"label_id": label(task, "neg"), "status": "draft"})
    assert draft.status_code == 200
    login("u1", "u1")
    got = (await client.get(url(task, "agreement"))).json()
    assert (got["rows_answered"], got["rows_compared"], got["rows_disagreeing"], got["value"]) == (1, 0, 0, None)
    assert (await client.get(url(task, "disagreements"))).json() == {"total": 0, "items": []}


async def test_when_everybody_says_the_same_there_is_no_coefficient_to_tell_it_from_chance(
    client, ready, db, login
) -> None:
    await team(db, login)
    task = await make(client)
    for who in ("u1", "u2"):
        login(who, who)
        await answer(client, task, 0, "pos")
    login("u1", "u1")
    got = (await client.get(url(task, "agreement"))).json()
    assert got["rows_compared"] == 1 and got["mean_row_agreement"] == 1 and got["value"] is None


async def test_only_the_people_who_edit_the_dataset_read_the_agreement(client, ready, db, login) -> None:
    await team(db, login)
    task = await make(client)
    login("u2", "u2")
    assert (await client.get(url(task, "agreement"))).status_code == 403
    assert (await client.get(url(task, "disagreements"))).status_code == 403
    login("u9", "stranger")
    assert (await client.get(url(task, "agreement"))).status_code == 404


async def test_numbers_have_a_mean_a_spread_and_an_agreement_against_the_scale(client, ready, db, login) -> None:
    await team(db, login)
    task = await make(
        client, name="score", type="regression", labels=[], text_column=None, scale={"min": 0, "max": 10, "step": 1}
    )
    for who, values in (("u1", (2, 5)), ("u2", (4, 5))):
        login(who, who)
        for row, value in enumerate(values):
            await answer(client, task, row, value=value)
    login("u1", "u1")
    got = (await client.get(url(task, "agreement"))).json()
    assert got["rows_compared"] == 2 and got["rows_disagreeing"] == 1
    item = (await client.get(url(task, "disagreements"))).json()["items"][0]
    assert item["row_index"] == 0
    assert item["agreement"] == pytest.approx(0.8)
    assert (item["consensus"]["mean"], item["consensus"]["median"], item["consensus"]["std"]) == (3, 3, 1)


async def test_the_stretches_of_a_sound_are_paired_by_overlap_and_merged(client, sounds, db, login) -> None:
    await share(db, "ada/birds", "u2", "annotator")
    await share(db, "ada/birds", "u3", "annotator")
    task = await make_timed(client, sounds, "audio_segments")
    bird, noise = (x["id"] for x in task["labels"])
    for who, regions in (
        ("u1", [region(bird, 0.0, 2.0)]),
        ("u2", [region(bird, 0.2, 2.2), region(noise, 2.3, 2.5)]),
        ("u3", [region(noise, 0.1, 2.1)]),
    ):
        login(who, who)
        assert (await put_regions(client, task, regions)).status_code == 200
    login("u1", "u1")
    got = (await client.get(url(task, "agreement"))).json()
    assert got["measure"] == "region_f1" and got["threshold"] == 0.5
    assert got["rows_compared"] == 1 and got["rows_disagreeing"] == 1
    item = (await client.get(url(task, "disagreements"))).json()["items"][0]
    merged = item["consensus"]["items"]
    assert len(merged) == 1  # the noise at the end was marked by one of three
    assert (merged[0]["start"], merged[0]["end"], merged[0]["label_id"], merged[0]["votes"]) == (0.1, 2.1, bird, 3)
    assert len(item["answers"]) == 3 and item["answers"][0]["answer"]["regions"]
    # a stricter overlap pairs fewer stretches
    strict = (await client.get(url(task, "agreement", iou=0.95))).json()
    assert strict["value"] < got["value"]


async def test_a_task_that_cannot_be_compared_yet_says_so(client, ready) -> None:
    task = await make(client, name="reviews", type="cell_review", text_column=None)
    assert (await client.get(url(task, "agreement"))).status_code == 422


async def test_the_entities_of_a_text_are_paired_by_their_characters(client, ready, db, login) -> None:
    await team(db, login)
    task = await make(client, name="entities", type="ner", labels=[{"name": "word"}, {"name": "other"}])
    word, other = label(task, "word"), label(task, "other")
    for who, spans in (
        ("u1", [{"label_id": word, "start": 0, "end": 5}]),  # "great"
        ("u2", [{"label_id": word, "start": 0, "end": 5}]),
        ("u3", [{"label_id": other, "start": 0, "end": 5}]),
    ):
        login(who, who)
        response = await client.put(answer_url(task), json={"spans": spans, "status": "submitted"})
        assert response.status_code == 200, response.text
    login("u1", "u1")
    got = (await client.get(url(task, "agreement"))).json()
    assert got["measure"] == "region_f1" and got["rows_disagreeing"] == 1
    item = (await client.get(url(task, "disagreements"))).json()["items"][0]
    assert [(m["start"], m["end"], m["label_id"], m["votes"]) for m in item["consensus"]["items"]] == [(0, 5, word, 3)]
