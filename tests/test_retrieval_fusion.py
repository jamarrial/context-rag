import pytest

from app.retrieval.fusion import reciprocal_rank_fusion


def test_an_entry_high_in_both_lists_beats_one_that_tops_a_single_list() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "d", "a"]])

    assert [entry for entry, _ in fused] == ["b", "a", "d", "c"]


def test_scores_add_one_over_k_plus_rank() -> None:
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b"]], k=10))

    assert fused["a"] == pytest.approx(1 / 11)
    assert fused["b"] == pytest.approx(1 / 12 + 1 / 11)


def test_equal_scores_keep_first_seen_order() -> None:
    fused = reciprocal_rank_fusion([["a"], ["b"]])

    assert [entry for entry, _ in fused] == ["a", "b"]


def test_no_lists_and_empty_lists_give_nothing() -> None:
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []
