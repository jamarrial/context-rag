import pytest

from app.llm.catalog import load_catalog


def test_catalog_names_both_retrieval_models() -> None:
    retrieval = load_catalog().retrieval

    assert "/" in retrieval.embedder
    assert "/" in retrieval.reranker
    assert retrieval.embedder != retrieval.reranker
    assert retrieval.max_chunk_tokens > 0


def test_catalog_returns_candidates_for_a_known_alias() -> None:
    assert load_catalog().candidates("evaluator")


def test_catalog_rejects_an_unknown_alias() -> None:
    with pytest.raises(KeyError, match="no-such-job"):
        load_catalog().candidates("no-such-job")
