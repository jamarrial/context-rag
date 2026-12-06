"""The model catalog: which model each job uses, read from ``models.toml``."""

import tomllib
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

CATALOG_FILE = Path(__file__).resolve().parent / "models.toml"


class ModelAlias(BaseModel):
    """The ordered model candidates for one job. The first is the default."""

    candidates: list[str] = Field(min_length=1)


class RetrievalModels(BaseModel):
    """The in-process retrieval models, and the chunk size that fits the embedder."""

    embedder: str = Field(min_length=1)
    reranker: str = Field(min_length=1)
    max_chunk_tokens: int = Field(gt=0)


class ModelCatalog(BaseModel):
    """Every model name the project uses, read from ``models.toml``."""

    aliases: dict[str, ModelAlias]
    retrieval: RetrievalModels

    def candidates(self, alias: str) -> list[str]:
        """Return the ordered model candidates for a job alias."""
        if alias not in self.aliases:
            raise KeyError(f"No alias named {alias!r} in {CATALOG_FILE.name}")
        return self.aliases[alias].candidates


@lru_cache
def load_catalog() -> ModelCatalog:
    """Load and validate the catalog file once per process."""
    with CATALOG_FILE.open("rb") as file:
        return ModelCatalog.model_validate(tomllib.load(file))
