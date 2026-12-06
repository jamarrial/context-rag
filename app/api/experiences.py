"""Routes for experiences."""

from fastapi import APIRouter, Response, status

from app.api.deps import CallerInOrg, ExperienceId
from app.api.paging import PageSize, PageToken
from app.api.responses import NO_EXPERIENCE, NO_ORG, problems
from app.domain.experience import Experience, ExperienceCreate, ExperiencePage
from app.services import experiences

router = APIRouter(prefix="/v1/orgs/{org}/experiences", tags=["experiences"])


@router.post(
    "",
    summary="Create an experience",
    status_code=status.HTTP_201_CREATED,
    response_description="The new experience",
    responses=problems(s404=NO_ORG),
)
async def create_experience(
    principal: CallerInOrg, body: ExperienceCreate
) -> Experience:
    """Create an experience in the organization, owned by the caller.

    An experience starts empty. Add its documents as items.
    """
    return await experiences.create_experience(principal, body)


@router.get(
    "",
    summary="List experiences",
    response_description="One page of experiences, newest first",
    responses=problems(s400="`page_token` is not one this API returned.", s404=NO_ORG),
)
async def list_experiences(
    principal: CallerInOrg, page_size: PageSize = 20, page_token: PageToken = None
) -> ExperiencePage:
    """List the organization's experiences, newest first.

    Deleted experiences are left out.
    """
    return await experiences.list_experiences(
        principal, page_size=page_size, page_token=page_token
    )


@router.get(
    "/{exp}",
    summary="Read an experience",
    response_description="The experience",
    responses=problems(s404=NO_EXPERIENCE),
)
async def get_experience(principal: CallerInOrg, exp: ExperienceId) -> Experience:
    """Read one experience. A deleted experience is not found."""
    return await experiences.get_experience(principal, exp)


@router.delete(
    "/{exp}",
    summary="Delete an experience",
    status_code=status.HTTP_204_NO_CONTENT,
    response_description="The experience is deleted",
    responses=problems(s404=NO_EXPERIENCE),
)
async def delete_experience(principal: CallerInOrg, exp: ExperienceId) -> Response:
    """Delete an experience.

    It leaves every list, and every later call that names it answers 404. Its
    items, their text and their uploaded files stay stored.
    """
    await experiences.delete_experience(principal, exp)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
