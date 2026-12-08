import pytest

from app.services.agreement import (
    INTERVAL,
    MULTI,
    NOMINAL,
    REGIONS,
    TRANSCRIPTION,
    Answer,
    Item,
    alpha,
    iou,
    judge,
    merge,
    pair_f1,
    summarize,
    wer,
)


def pick(who: str, label: str | None) -> Answer:
    return Answer(who, label=label)


def test_the_overlap_of_two_stretches_is_intersection_over_union() -> None:
    assert iou(Item(0, 2), Item(0, 2)) == 1
    assert iou(Item(0, 2), Item(1, 3)) == pytest.approx(1 / 3)
    assert iou(Item(0, 1), Item(1, 2)) == 0
    assert iou(Item(0, 1), Item(5, 6)) == 0


def test_the_word_error_rate_counts_the_words_to_change() -> None:
    assert wer("the cat sat", "the cat sat") == 0
    assert wer("the cat sat", "the dog sat") == pytest.approx(1 / 3)
    assert wer("the cat sat", "the sat") == pytest.approx(1 / 3)
    assert wer("", "") == 0
    assert wer("", "word") == 1
    assert wer("one", "") == 1


def test_alpha_is_one_for_a_perfect_agreement_and_nothing_when_there_is_nothing_to_compare() -> None:
    assert alpha([["a", "a"], ["b", "b"], ["a", "a"]], interval=False) == pytest.approx(1)
    assert alpha([["a", "a"], ["a", "a"]], interval=False) is None  # one label only: no disagreement to measure
    assert alpha([["a"], ["b"]], interval=False) is None  # nobody was compared with anybody
    assert alpha([], interval=False) is None


def test_alpha_matches_the_value_worked_out_by_hand() -> None:
    # 8 values (5 a, 3 b): expected disagreement (64 - 25 - 9) / (8 * 7); observed: one unit of four differs, 2 / 8.
    units = [["a", "a"], ["b", "b"], ["a", "b"], ["a", "a"]]
    assert alpha(units, interval=False) == pytest.approx(1 - (2 / 8) / (30 / 56))


def test_alpha_for_numbers_uses_the_square_of_the_difference() -> None:
    assert alpha([[1, 1], [5, 5], [3, 3]], interval=True) == pytest.approx(1)
    assert alpha([[1, 5], [5, 1], [3, 3]], interval=True) < 0  # worse than chance


def test_a_row_is_a_vote_and_a_tie_goes_to_the_label_listed_first() -> None:
    order = {"pos": 0, "neg": 1}
    row = [pick("a", "neg"), pick("b", "pos"), pick("c", "pos")]
    done = judge(NOMINAL, row, order=order)
    assert done.consensus.label == "pos" and done.consensus.votes == {"neg": 1, "pos": 2}
    assert done.agreement == pytest.approx(1 / 3)  # one pair of three agrees
    tie = judge(NOMINAL, [pick("a", "neg"), pick("b", "pos")], order=order)
    assert tie.consensus.label == "pos" and tie.agreement == 0
    assert judge(NOMINAL, [pick("a", "neg")]).agreement is None  # alone: nothing to compare with


def test_several_labels_are_a_majority_of_yes_and_a_jaccard_index() -> None:
    row = [
        Answer("a", labels=frozenset({"x", "y"})),
        Answer("b", labels=frozenset({"x"})),
        Answer("c", labels=frozenset({"x", "z"})),
    ]
    done = judge(MULTI, row, order={"x": 0, "y": 1, "z": 2})
    assert done.consensus.labels == ("x",)
    assert done.agreement == pytest.approx((1 / 2 + 1 / 3 + 1 / 2) / 3)
    assert judge(MULTI, [Answer("a"), Answer("b")]).agreement == 1  # both said "none"


def test_a_number_is_a_mean_and_an_agreement_against_the_width_of_the_scale() -> None:
    row = [Answer("a", value=2.0), Answer("b", value=4.0)]
    done = judge(INTERVAL, row, span=10)
    assert (done.consensus.mean, done.consensus.median, done.consensus.std) == (3, 3, 1)
    assert done.agreement == pytest.approx(0.8)
    far = judge(INTERVAL, [Answer("a", value=0.0), Answer("b", value=10.0)], span=10)
    assert far.agreement == 0
    assert judge(INTERVAL, [Answer("a", value=1.0)], span=10).agreement is None


def regions(*items: Item) -> tuple[Item, ...]:
    return items


def test_two_annotators_who_mark_the_same_stretches_with_the_same_labels_agree_fully() -> None:
    a = regions(Item(0, 2, "bird"), Item(3, 4, "noise"))
    assert pair_f1(REGIONS, a, a, 0.5) == 1
    assert pair_f1(REGIONS, a, (), 0.5) == 0
    assert pair_f1(REGIONS, (), (), 0.5) == 1


def test_a_stretch_with_another_label_or_too_far_away_does_not_count() -> None:
    a = regions(Item(0, 2, "bird"))
    assert pair_f1(REGIONS, a, regions(Item(0, 2, "noise")), 0.5) == 0
    assert pair_f1(REGIONS, a, regions(Item(1.5, 3.5, "bird")), 0.5) == 0  # IoU 0.14
    assert pair_f1(REGIONS, a, regions(Item(0.2, 2.2, "bird")), 0.5) == 1  # IoU 0.82
    one_extra = regions(Item(0, 2, "bird"), Item(5, 6, "bird"))
    assert pair_f1(REGIONS, a, one_extra, 0.5) == pytest.approx(2 / 3)


def test_the_best_pairs_are_made_first() -> None:
    a = regions(Item(0, 2, "bird"), Item(0, 2.2, "noise"))
    b = regions(Item(0, 2.2, "noise"))
    # the noise of b can be paired with the bird of a (a little more overlap), but pairs that agree come first
    assert pair_f1(REGIONS, a, b, 0.5) == pytest.approx(2 / 3)


def test_a_transcription_counts_for_what_the_words_left() -> None:
    a = regions(Item(0, 2, "ada", text="the cat sat"))
    b = regions(Item(0, 2, "ada", text="the dog sat"))
    assert pair_f1(TRANSCRIPTION, a, b, 0.5) == pytest.approx(2 / 3)
    other = regions(Item(0, 2, "eve", text="the cat sat"))
    assert pair_f1(TRANSCRIPTION, a, other, 0.5) == 0  # another speaker


def test_the_stretches_most_of_the_annotators_marked_are_merged_with_median_bounds() -> None:
    answers = [
        Answer("a", items=regions(Item(0.0, 2.0, "bird"), Item(9, 10, "noise"))),
        Answer("b", items=regions(Item(0.2, 2.2, "bird"))),
        Answer("c", items=regions(Item(0.1, 2.1, "noise"))),
    ]
    merged = merge(REGIONS, answers, 0.5, {"bird": 0, "noise": 1})
    assert len(merged) == 1  # the stretch of 9 to 10 was marked by one of three
    assert (merged[0].start, merged[0].end) == (0.1, 2.1)
    assert merged[0].label == "bird" and merged[0].votes == 3  # two birds against one noise


def test_a_group_has_one_stretch_of_each_annotator_at_most() -> None:
    answers = [
        Answer("a", items=regions(Item(0, 2, "x"), Item(0, 2, "x"))),
        Answer("b", items=regions(Item(0, 2, "x"))),
    ]
    merged = merge(REGIONS, answers, 0.5)
    assert len(merged) == 1 and merged[0].votes == 2  # the second one of `a` would be alone in its own group


def test_the_text_kept_is_the_one_closest_to_the_others() -> None:
    answers = [
        Answer("a", items=regions(Item(0, 2, "ada", text="the cat sat"))),
        Answer("b", items=regions(Item(0, 2, "ada", text="the cat sat"))),
        Answer("c", items=regions(Item(0, 2, "ada", text="a bat sat"))),
    ]
    assert merge(TRANSCRIPTION, answers, 0.5)[0].text == "the cat sat"


def test_a_task_is_summed_up_over_the_rows_with_several_annotators() -> None:
    rows = [
        [pick("a", "x"), pick("b", "x")],
        [pick("a", "y"), pick("b", "y")],
        [pick("a", "x")],  # alone: not counted
    ]
    done = summarize(NOMINAL, rows)
    assert done.rows == 2 and done.value == pytest.approx(1) and done.mean_row_agreement == 1
    assert summarize(NOMINAL, [[pick("a", "x")]]).value is None
    segs = summarize(
        REGIONS, [[Answer("a", items=regions(Item(0, 1, "x"))), Answer("b", items=regions(Item(0, 1, "x")))]]
    )
    assert segs.measure == "region_f1" and segs.value == 1
    spoken = summarize(
        TRANSCRIPTION,
        [
            [
                Answer("a", items=regions(Item(0, 1, "s", text="a b"))),
                Answer("b", items=regions(Item(0, 1, "s", text="a c"))),
            ]
        ],
    )
    assert spoken.wer == pytest.approx(0.5) and spoken.value == pytest.approx(0.5)
