"""The route that searches within one experience."""

from fastapi import APIRouter

from app.api.deps import CallerInOrganization, ExperienceId
from app.api.responses import NO_LIVE_EXPERIENCE, problems
from app.domain.search import SearchRequest, SearchResult
from app.services.search import search_experience

router = APIRouter(
    prefix="/v1/organizations/{organization}/experiences", tags=["search"]
)


@router.post(
    "/{experience}:search",
    summary="Search within an experience",
    response_description="The chunks that best answer the query, best first",
    responses=problems(s404=NO_LIVE_EXPERIENCE),
)
async def search(
    principal: CallerInOrganization, experience: ExperienceId, body: SearchRequest
) -> SearchResult:
    """Find the passages of one experience's documents that best answer a query.

    Only the experience in the route is searched. Candidates come from two
    lists, one by meaning and one by shared words, and a reranking model
    orders them. Each result says which item it comes from and where in the
    document it sits.
    """
    return await search_experience(principal, experience, body)
