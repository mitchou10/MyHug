import pytest

from tests.routers.test_annotations import answer_url, label, make
from tests.routers.test_dataset_files import work as work
from tests.routers.test_preannotations import item, propose, start
from tests.routers.test_preannotations import ready as ready

__all__ = ["ready", "work"]  # train: 5 rows, test: 2


@pytest.fixture
async def scored(client, ready):
    """Proposals for rows 0 to 3 of train, sure to 0.9, 0.3, 0.6, and one that does not say."""
    task = await make(client)
    run = await start(client, task)
    pos, neg = label(task, "pos"), label(task, "neg")
    await propose(
        client, run, item(0, pos, confidence=0.9), item(1, neg, confidence=0.3), item(2, pos, confidence=0.6),
        item(3, neg, confidence=None),
    )  # fmt: skip
    return task, run, pos, neg


def url(task: dict, query: str) -> str:
    return f"/api/tasks/{task['id']}/rows?split=train&{query}"


async def test_a_threshold_hides_the_proposals_that_are_less_sure_and_keeps_the_ones_that_do_not_say(
    client, scored
) -> None:
    task, *_ = scored
    page = (await client.get(url(task, "min_confidence=0.6"))).json()
    shown = {r["row_index"] for r in page["rows"] if r["proposal"]}
    assert shown == {0, 2, 3}  # 0.3 is hidden; the one that does not say is not known to be below
    assert page["total"] == 5 and page["left"] is None  # the rows stay: only the proposals are hidden
    assert {r["row_index"] for r in (await client.get(url(task, ""))).json()["rows"] if r["proposal"]} == {0, 1, 2, 3}
    assert (await client.get(url(task, "min_confidence=1.5"))).status_code == 422


async def test_a_review_lists_the_rows_with_a_proposal_from_the_least_sure(client, scored) -> None:
    task, *_ = scored
    asc = (await client.get(url(task, "order=confidence_asc"))).json()
    assert [r["row_index"] for r in asc["rows"]] == [1, 2, 0, 3] and asc["total"] == 4 and asc["left"] == 4
    assert asc["rows"][0]["text"] and asc["rows"][0]["proposal"]["confidence"] == 0.3
    desc = (await client.get(url(task, "order=confidence_desc"))).json()
    assert [r["row_index"] for r in desc["rows"]] == [0, 2, 1, 3]
    window = (await client.get(url(task, "order=confidence_asc&offset=1&limit=2"))).json()
    assert [r["row_index"] for r in window["rows"]] == [2, 0] and window["total"] == 4
    both = (await client.get(url(task, "order=confidence_asc&min_confidence=0.5"))).json()
    assert [r["row_index"] for r in both["rows"]] == [2, 0, 3] and both["total"] == 3


async def test_an_answered_row_stays_in_the_review_and_is_no_longer_left(client, scored) -> None:
    task, _, pos, _ = scored
    first = (await client.get(url(task, "order=confidence_asc"))).json()["rows"][0]
    assert first["row_index"] == 1
    kept = await client.put(answer_url(task, row=1), json={"label_id": pos, "proposal_id": first["proposal"]["id"]})
    assert kept.status_code == 200, kept.text
    after = (await client.get(url(task, "order=confidence_asc"))).json()
    assert [r["row_index"] for r in after["rows"]] == [1, 2, 0, 3] and after["left"] == 3  # it did not move
    assert after["rows"][0]["mine"] is not None and after["rows"][0]["proposal"] is None


async def test_a_review_is_not_filtered_sorted_or_for_somebody_who_cannot_answer(client, scored, login) -> None:
    task, *_ = scored
    assert (await client.get(url(task, "order=confidence_asc&filter=todo"))).status_code == 422
    assert (await client.get(url(task, "order=sideways"))).status_code == 422
    login("u2", "bob")
    assert (await client.get(url(task, "order=confidence_asc"))).status_code in (403, 404)


async def test_the_statistics_tell_how_the_model_does_by_band_of_confidence(client, scored) -> None:
    task, _, pos, neg = scored
    rows = (await client.get(url(task, "order=confidence_desc"))).json()["rows"]
    by = {r["row_index"]: r["proposal"]["id"] for r in rows}
    await client.put(answer_url(task, row=0), json={"label_id": pos, "proposal_id": by[0]})  # 0.9: kept
    await client.put(answer_url(task, row=2), json={"label_id": neg, "proposal_id": by[2]})  # 0.6: corrected
    await client.post(f"/api/proposals/{by[1]}/reject", json={})  # 0.3: rejected
    await client.put(answer_url(task, row=3), json={"label_id": pos, "proposal_id": by[3]})  # does not say
    (model,) = (await client.get(f"/api/tasks/{task['id']}/preannotations/stats")).json()["models"]
    assert model["decided"] == 4
    bands = {(b["low"], b["high"]): b for b in model["bands"]}
    assert set(bands) == {(0.8, 1.0), (0.6, 0.8), (0.2, 0.4)}  # the one that did not say is in none
    assert (bands[(0.8, 1.0)]["accepted"], bands[(0.8, 1.0)]["accept_rate"]) == (1, 1.0)
    assert (bands[(0.6, 0.8)]["edited"], bands[(0.6, 0.8)]["accept_rate"]) == (1, 0.0)
    assert bands[(0.2, 0.4)]["rejected"] == 1
