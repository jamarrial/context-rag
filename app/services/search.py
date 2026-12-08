"""Search within one experience."""

from uuid import UUID

from anyio import to_thread

from app.db import repositories
from app.db.engine import session_factory
from app.domain.errors import NotFoundError
from app.domain.limits import SEARCH_LIMITS, SearchLimits
from app.domain.locator import ChunkLocator
from app.domain.principal import Principal
from app.domain.search import SearchHit, SearchRequest, SearchResult
from app.retrieval.fusion import reciprocal_rank_fusion
from app.services.runtime import get_runtime


async def search_experience(
    principal: Principal,
    experience_id: UUID,
    request: SearchRequest,
    *,
    limits: SearchLimits = SEARCH_LIMITS,
) -> SearchResult:
    """Find the chunks of one experience that best answer a query.

    Five steps, in order. Only chunks of this organization and this experience
    are considered. Two candidate lists are taken from them: the nearest by
    exact cosine distance, and those that share a word with the query. The
    lists are merged by reciprocal rank fusion. A reranking model scores each
    merged candidate against the query. The highest scores are returned.

    Args:
        principal: The caller.
        experience_id: The experience to search. No other is ever read.
        request: The query and how many chunks to return.
        limits: How deep each candidate list goes.

    Returns:
        At most ``request.max_results`` chunks, best first.

    Raises:
        NotFoundError: There is no such experience, or it has been deleted.
    """
    runtime = get_runtime()
    org_id = principal.org_id
    async with session_factory()() as session:
        if await repositories.get_experience(session, org_id, experience_id) is None:
            raise NotFoundError("experience")
    # No session is open while the model runs: its first call loads the model.
    query_vector = await to_thread.run_sync(runtime.embedder.embed_query, request.query)
    async with session_factory()() as session:
        by_vector = await repositories.vector_candidates(
            session, org_id, experience_id, query_vector, limit=limits.candidate_depth
        )
        by_keyword = await repositories.keyword_candidates(
            session, org_id, experience_id, request.query, limit=limits.candidate_depth
        )
        fused = reciprocal_rank_fusion([by_vector, by_keyword], k=limits.rrf_k)
        rows = await repositories.chunks_with_titles(
            session, org_id, experience_id, [chunk_id for chunk_id, _ in fused]
        )
    if not rows:
        return SearchResult(results=[])
    by_id = {chunk.id: (chunk, title) for chunk, title in rows}
    candidates = [(chunk_id, score) for chunk_id, score in fused if chunk_id in by_id]
    scores = await to_thread.run_sync(
        runtime.reranker.score,
        request.query,
        [by_id[chunk_id][0].embedded_text for chunk_id, _ in candidates],
    )
    vector_rank = {chunk_id: rank for rank, chunk_id in enumerate(by_vector, start=1)}
    keyword_rank = {chunk_id: rank for rank, chunk_id in enumerate(by_keyword, start=1)}
    hits = [
        SearchHit(
            chunk_id=chunk_id,
            item_id=by_id[chunk_id][0].item_id,
            item_title=by_id[chunk_id][1],
            text=by_id[chunk_id][0].text,
            locator=ChunkLocator.model_validate(by_id[chunk_id][0].locator),
            rerank_score=rerank_score,
            fused_score=fused_score,
            vector_rank=vector_rank.get(chunk_id),
            keyword_rank=keyword_rank.get(chunk_id),
        )
        for (chunk_id, fused_score), rerank_score in zip(
            candidates, scores, strict=True
        )
    ]
    hits.sort(key=lambda hit: hit.rerank_score, reverse=True)
    wanted = request.max_results or limits.default_max_results
    return SearchResult(results=hits[:wanted])
