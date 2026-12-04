import tomllib
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

CATALOG_FILE = Path(__file__).resolve().parent / "models.toml"


class ModelAlias(BaseModel):
    candidates: list[str] = Field(min_length=1)


class ModelCatalog(BaseModel):
    aliases: dict[str, ModelAlias]

    def candidates(self, alias: str) -> list[str]:
        if alias not in self.aliases:
            raise KeyError(f"No alias named {alias!r} in {CATALOG_FILE.name}")
        return self.aliases[alias].candidates


@lru_cache
def load_catalog() -> ModelCatalog:
    with CATALOG_FILE.open("rb") as file:
        return ModelCatalog.model_validate(tomllib.load(file))
