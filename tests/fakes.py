"""Stand-ins for the models, so a test needs no model and no network."""

import hashlib
import math
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from sqlalchemy import text

from app.db.engine import get_engine
from app.db.models import EMBEDDING_DIMENSIONS
from app.domain.principal import Principal
from app.domain.profile import ModelProfile
from app.llm.catalog import load_catalog
from app.llm.gateway import ModelAnswer, ModelCallError
from app.services.runtime import Runtime

WORD = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")


def words(value: str) -> list[str]:
    return WORD.findall(value.lower())


@dataclass
class FakeEmbedder:
    """Puts each word in a fixed slot, so texts that share words are close."""

    model_name: str = "fake-embedder"
    fail_documents: bool = False
    document_calls: int = 0

    def _vector(self, value: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        for word in words(value):
            slot = int(hashlib.sha256(word.encode()).hexdigest(), 16)
            vector[slot % EMBEDDING_DIMENSIONS] += 1.0
        length = math.sqrt(sum(part * part for part in vector)) or 1.0
        return [part / length for part in vector]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.document_calls += 1
        if self.fail_documents:
            raise RuntimeError("the embedder is down")
        return [self._vector(value) for value in texts]

    def embed_query(self, value: str) -> list[float]:
        return self._vector(value)


class FakeReranker:
    """Scores a passage by how many of the query's words it holds."""

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        wanted = set(words(query))
        return [float(len(wanted & set(words(passage)))) for passage in passages]


@dataclass
class FakeProfiler:
    """Answers every document the same way, and counts the calls."""

    fail_with: str | None = None
    texts: list[str] = field(default_factory=list)
    before_answer: Callable[[], Awaitable[None]] | None = None
    """Runs while the model is "thinking", to change the database under an ingest."""

    async def __call__(self, document_text: str) -> ModelAnswer[ModelProfile]:
        self.texts.append(document_text)
        if self.before_answer is not None:
            await self.before_answer()
        if self.fail_with:
            raise ModelCallError(self.fail_with, "the fake profiler was told to fail")
        return ModelAnswer(
            output=ModelProfile(
                document_kind="OTHER",
                language="en",
                summary="A document. It says things.",
            ),
            model_name="fake:profiler",
        )


def fake_runtime(
    *,
    embedder: FakeEmbedder | None = None,
    profiler: FakeProfiler | None = None,
    max_chunk_tokens: int = 64,
) -> Runtime:
    """Build a runtime of fakes. The chunker still counts with the real tokenizer."""
    return Runtime(
        embedder=embedder or FakeEmbedder(),
        reranker=FakeReranker(),
        tokenizer_model=load_catalog().retrieval.embedder,
        max_chunk_tokens=max_chunk_tokens,
        profile_call=profiler or FakeProfiler(),
    )


async def second_organization() -> Principal:
    """Create another organization with one user, by hand, and return its caller."""
    org_id, user_id = uuid4(), uuid4()
    async with get_engine().begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO organization (id, slug, name) VALUES (:id, :slug, 'Other')"
            ),
            {"id": org_id, "slug": f"other-{org_id.hex[:8]}"},
        )
        await connection.execute(
            text("INSERT INTO app_user (id, org_id, name) VALUES (:id, :org, 'Other')"),
            {"id": user_id, "org": org_id},
        )
    return Principal(user_id=user_id, org_id=org_id)


async def count(table: str, **where: UUID | str) -> int:
    """Count the rows of a table that match every given column value."""
    clause = " AND ".join(f"{column} = :{column}" for column in where) or "TRUE"
    async with get_engine().connect() as connection:
        result = await connection.scalar(
            text(f"SELECT count(*) FROM {table} WHERE {clause}"), where
        )
    return int(result or 0)
