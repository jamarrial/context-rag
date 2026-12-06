"""The numbers that bound an upload, a profile and a search.

Each number has one home here. The chunk token limit is tied to the embedder,
so it lives beside it in ``app/llm/models.toml``.
"""

from pydantic import BaseModel, ConfigDict, Field


class IngestLimits(BaseModel):
    """What an upload may be, and how much of it the profiler is sent."""

    model_config = ConfigDict(frozen=True, use_attribute_docstrings=True)

    max_upload_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    """The largest file an upload may be, in bytes."""

    max_pages: int = Field(default=100, gt=0)
    """The most pages a document may have."""

    profile_max_chars: int = Field(default=24_000, gt=0)
    """How many characters of a document's text the profiler is sent."""

    profile_retries: int = Field(default=2, ge=0)
    """How many times the profiler is asked again after an invalid answer."""

    profile_timeout_s: float = Field(default=120.0, gt=0)
    """How many seconds one profiling call may take, retries included."""

    max_quote_places: int = Field(default=20, gt=0)
    """The most places a key field's words may occur at. Words found at more places identify nothing, and the field is dropped."""

    operation_stale_s: float = Field(default=1800.0, gt=0)
    """How many seconds an operation may stay unfinished before the same upload may start it again."""


class SearchLimits(BaseModel):
    """How deep a search looks and how much it returns."""

    model_config = ConfigDict(frozen=True, use_attribute_docstrings=True)

    candidate_depth: int = Field(default=20, gt=0)
    """How many chunks the vector list and the full-text list each contribute."""

    default_top_k: int = Field(default=5, gt=0)
    """How many chunks a search returns when the caller names no number."""

    max_top_k: int = Field(default=20, gt=0)
    """The most chunks a caller may ask a search to return."""

    rrf_k: int = Field(default=60, gt=0)
    """The constant of reciprocal rank fusion. A larger value flattens the top ranks."""


INGEST_LIMITS = IngestLimits()
SEARCH_LIMITS = SearchLimits()
