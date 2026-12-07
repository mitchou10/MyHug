import pytest

from app.services.proposal_diff import effort, same

A, B = "00000000-0000-0000-0000-00000000000a", "00000000-0000-0000-0000-00000000000b"


def span(start: int, end: int, label: str = A) -> dict:
    return {"start": start, "end": end, "label_id": label}


def test_a_reason_is_a_comment_not_a_correction() -> None:
    assert same({"label_id": A}, {"label_id": A, "reason": "obvious"})
    assert effort("classification", {"label_id": A}, {"label_id": A, "reason": "x"}, None) == 0


def test_a_label_is_the_same_or_it_is_not() -> None:
    assert effort("classification", {"label_id": A}, {"label_id": B}, None) == 1


@pytest.mark.parametrize(("given", "expected"), [("5", 0.0), ("7.5", 0.25), ("0", 0.5), ("10", 0.5)])
def test_a_number_is_measured_against_the_scale(given: str, expected: float) -> None:
    assert effort("regression", {"value": "5"}, {"value": given}, (0.0, 10.0)) == pytest.approx(expected, abs=1e-6)


def test_the_effort_of_a_number_is_never_above_one() -> None:
    assert effort("regression", {"value": "0"}, {"value": "100"}, (0.0, 10.0)) == 1


def test_passages_are_matched_by_their_overlap_and_their_label() -> None:
    same_spans = {"spans": [span(0, 4), span(10, 14)]}
    assert effort("ner", same_spans, {"spans": [span(10, 14), span(0, 4)]}, None) == 0
    # One of two passages kept, nothing added: precision 1/1, recall 1/2.
    assert effort("ner", {"spans": [span(0, 4)]}, {"spans": [span(0, 4), span(10, 14)]}, None) == pytest.approx(1 / 3)
    assert effort("ner", {"spans": [span(0, 4)]}, {"spans": [span(0, 4, B)]}, None) == 1
    assert effort("ner", {"spans": [span(0, 4)]}, {"spans": [span(20, 24)]}, None) == 1


def test_questions_are_compared_in_order_and_an_added_one_counts_whole() -> None:
    one = {"pairs": [{"question": "Who?", "answer": "Ada"}]}
    two = {"pairs": [{"question": "Who?", "answer": "Ada"}, {"question": "When?", "answer": "1815"}]}
    assert effort("qa", one, two, None) == pytest.approx(0.5)
    assert effort("qa", one, {"pairs": [{"question": "Who?", "answer": "Ada"}]}, None) == 0
    changed = effort("qa", one, {"pairs": [{"question": "Who?", "answer": "Lovelace"}]}, None)
    assert 0 < changed < 1


def test_cells_count_the_columns_that_differ() -> None:
    def cell(column: str, fix: str = "") -> dict:
        return {"column": column, "issue_label_id": A, "corrected_value": fix}

    proposed = {"cells": [cell("age"), cell("city")]}
    assert effort("cell_review", proposed, {"cells": [cell("city"), cell("age")]}, None) == 0
    assert effort("cell_review", proposed, {"cells": [cell("age")]}, None) == pytest.approx(0.5)
    assert effort("cell_review", proposed, {"cells": [cell("age", "12"), cell("city")]}, None) == pytest.approx(0.5)
