"""The models and settings the services run with.

The real ones are built from the model catalog on first use. A test swaps in
its own with ``set_runtime``.
"""

from dataclasses import dataclass

from app.llm.catalog import load_catalog
from app.retrieval.embedder import Embedder, sentence_transformer_embedder
from app.retrieval.reranker import Reranker, cross_encoder_reranker
from app.services.profiling import ProfileCall


@dataclass(frozen=True)
class Runtime:
    """What ingest and search need besides the database."""

    embedder: Embedder
    reranker: Reranker
    tokenizer_model: str
    max_chunk_tokens: int
    profile_call: ProfileCall | None = None
    """Asks the profiling model. None uses the profiler behind the catalog alias."""


_runtime: Runtime | None = None


def get_runtime() -> Runtime:
    """Return the runtime, building the real one from the catalog on first use.

    No model is loaded here. Each loads when it is first called.
    """
    global _runtime
    if _runtime is None:
        retrieval = load_catalog().retrieval
        _runtime = Runtime(
            embedder=sentence_transformer_embedder(retrieval.embedder),
            reranker=cross_encoder_reranker(retrieval.reranker),
            tokenizer_model=retrieval.embedder,
            max_chunk_tokens=retrieval.max_chunk_tokens,
        )
    return _runtime


def set_runtime(runtime: Runtime | None) -> None:
    """Replace the runtime. None makes the next use build the real one again."""
    global _runtime
    _runtime = runtime
