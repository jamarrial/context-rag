"""A search within one experience, and what it finds."""

from uuid import UUID

from pydantic import Field

from app.domain.base import ApiModel
from app.domain.limits import SEARCH_LIMITS
from app.domain.locator import ChunkLocator


class SearchRequest(ApiModel):
    """What to look for in one experience."""

    query: str = Field(min_length=1, max_length=2000)
    """What to find, phrased like the evidence it should match."""

    top_k: int = Field(
        default=SEARCH_LIMITS.default_top_k, ge=1, le=SEARCH_LIMITS.max_top_k
    )
    """How many chunks to return."""


class SearchHit(ApiModel):
    """One chunk a search found."""

    chunk_id: UUID
    """The id of the stored passage. It stays the same until the item is read again."""

    item_id: UUID
    """The item the chunk comes from."""

    item_title: str
    """The name that item was uploaded under."""

    text: str
    """The chunk's text, as it appears in the document."""

    locator: ChunkLocator
    """Where the chunk came from in the document."""

    rerank_score: float
    """How well the chunk answers the query, by the reranking model. Hits are ordered by it, highest first."""

    fused_score: float
    """The chunk's reciprocal-rank-fusion score over the two candidate lists."""

    vector_rank: int | None
    """The chunk's rank in the vector list, counted from 1. `null` when it was not in that list."""

    keyword_rank: int | None
    """The chunk's rank in the full-text list, counted from 1. `null` when it was not in that list."""


class SearchResult(ApiModel):
    """The chunks a search found, best first."""

    hits: list[SearchHit]
    """At most `top_k` chunks. Empty when the experience has no searchable text."""
