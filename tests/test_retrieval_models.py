import math

from app.db.models import EMBEDDING_DIMENSIONS
from app.llm.catalog import load_catalog
from app.retrieval.embedder import (
    Embedder,
    SentenceTransformerEmbedder,
    sentence_transformer_embedder,
)
from app.retrieval.reranker import Reranker, cross_encoder_reranker

QUERY = "Issue date of the income document"
PASSAGES = ["Pay stub issued on 3 October 2026.", "The applicant lives in Ohio."]


def cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def test_nothing_is_loaded_until_a_model_is_used() -> None:
    embedder = SentenceTransformerEmbedder("org/never-downloaded")

    assert embedder.model_name == "org/never-downloaded"
    assert embedder.embed_documents([]) == []


def test_the_catalog_embedder_fills_the_vector_column_and_ranks_by_meaning() -> None:
    name = load_catalog().retrieval.embedder
    embedder: Embedder = sentence_transformer_embedder(name)

    documents = embedder.embed_documents(PASSAGES)
    query = embedder.embed_query(QUERY)

    assert embedder.model_name == name
    assert [len(vector) for vector in [*documents, query]] == [EMBEDDING_DIMENSIONS] * 3
    # The model computes in half precision, so a unit vector is unit to two places.
    assert math.isclose(cosine(query, query), 1.0, abs_tol=1e-2)
    assert cosine(query, documents[0]) > cosine(query, documents[1])
    assert sentence_transformer_embedder(name) is embedder


def test_the_catalog_reranker_scores_the_answering_passage_higher() -> None:
    reranker: Reranker = cross_encoder_reranker(load_catalog().retrieval.reranker)

    scores = reranker.score(QUERY, PASSAGES)

    assert len(scores) == 2
    assert scores[0] > scores[1]
    assert reranker.score(QUERY, []) == []
