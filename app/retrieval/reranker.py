"""Score a passage against a query, behind an interface."""

from collections.abc import Sequence
from functools import lru_cache
from threading import Lock
from typing import Protocol

from sentence_transformers import CrossEncoder


class Reranker(Protocol):
    """Scores how well each passage answers a query."""

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """Return one score for each passage, in the order given. Higher is better."""
        ...


class CrossEncoderReranker:
    """A reranker that runs a cross-encoder model in this process.

    The model is loaded on first use and kept. Calls block while the model
    runs, so call them from a worker thread.
    """

    def __init__(self, model_name: str) -> None:
        """Name the model. Nothing is loaded yet.

        Args:
            model_name: A Hugging Face repository, such as the catalog's reranker.
        """
        self._model_name = model_name
        self._model: CrossEncoder | None = None
        self._lock = Lock()

    def _loaded(self) -> CrossEncoder:
        if self._model is None:
            self._model = CrossEncoder(self._model_name)
        return self._model

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """Return one score for each passage, in the order given. Higher is better."""
        if not passages:
            return []
        # One thread uses the model at a time, loading it included.
        with self._lock:
            scores = self._loaded().predict(
                [(query, passage) for passage in passages], show_progress_bar=False
            )
        return [float(score) for score in scores]


@lru_cache
def cross_encoder_reranker(model_name: str) -> CrossEncoderReranker:
    """Return the one reranker of this process for ``model_name``."""
    return CrossEncoderReranker(model_name)
