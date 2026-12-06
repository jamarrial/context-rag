"""The route that searches within one experience."""

from fastapi import APIRouter

from app.api.deps import CallerInOrg, ExperienceId
from app.api.responses import NO_EXPERIENCE, problems
from app.domain.search import SearchRequest, SearchResult
from app.services.search import search_experience

router = APIRouter(prefix="/v1/orgs/{org}/experiences", tags=["search"])


@router.post(
    "/{exp}:search",
    summary="Search within an experience",
    response_description="The chunks that best answer the query, best first",
    responses=problems(s404=NO_EXPERIENCE),
)
async def search(
    principal: CallerInOrg, exp: ExperienceId, body: SearchRequest
) -> SearchResult:
    """Find the passages of one experience's documents that best answer a query.

    Only the experience in the route is searched. Candidates come from two
    lists, one by meaning and one by shared words, and a reranking model
    orders them. Each hit says which item it comes from and where in the
    document it sits.
    """
    return await search_experience(principal, exp, body)
