"""Turn text into vectors, behind an interface the rest of the code depends on."""

from collections.abc import Sequence
from functools import lru_cache
from threading import Lock
from typing import Protocol

import numpy as np
from sentence_transformers import SentenceTransformer


class Embedder(Protocol):
    """Turns documents and queries into vectors in one shared space."""

    @property
    def model_name(self) -> str:
        """The name stored beside every vector this embedder makes."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector for each text that will be searched."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Return the vector of a search query."""
        ...


class SentenceTransformerEmbedder:
    """An embedder that runs a Sentence Transformers model in this process.

    The model is loaded on first use and kept. Calls block while the model
    runs, so call them from a worker thread.
    """

    def __init__(self, model_name: str) -> None:
        """Name the model. Nothing is loaded yet.

        Args:
            model_name: A Hugging Face repository, such as the catalog's embedder.
        """
        self._model_name = model_name
        self._model: SentenceTransformer | None = None
        self._lock = Lock()

    @property
    def model_name(self) -> str:
        """The Hugging Face repository of the model."""
        return self._model_name

    def _loaded(self) -> SentenceTransformer:
        if self._model is None:
            self._model = SentenceTransformer(self._model_name)
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one unit-length vector for each text, in the order given."""
        if not texts:
            return []
        # One thread uses the model at a time, loading it included.
        with self._lock:
            vectors = self._loaded().encode_document(
                list(texts), normalize_embeddings=True, show_progress_bar=False
            )
        return [[float(value) for value in row] for row in np.asarray(vectors)]

    def embed_query(self, text: str) -> list[float]:
        """Return the unit-length vector of a query.

        The model's own query instruction is applied, so a query and the
        documents that answer it land close together.
        """
        with self._lock:
            vectors = self._loaded().encode_query(
                [text], normalize_embeddings=True, show_progress_bar=False
            )
        return [float(value) for value in np.asarray(vectors)[0]]


@lru_cache
def sentence_transformer_embedder(model_name: str) -> SentenceTransformerEmbedder:
    """Return the one embedder of this process for ``model_name``."""
    return SentenceTransformerEmbedder(model_name)
