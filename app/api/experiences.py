"""Routes for experiences."""

from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CallerInOrganization, ExperienceId
from app.api.paging import MaxPageSize, PageToken
from app.api.responses import BAD_PAGE_TOKEN, NO_EXPERIENCE, NO_ORGANIZATION, problems
from app.domain.experience import Experience, ExperienceCreate, ExperiencePage
from app.domain.paging import page_size
from app.services import experiences

router = APIRouter(
    prefix="/v1/organizations/{organization}/experiences", tags=["experiences"]
)

IncludeDeleted = Annotated[
    bool,
    Query(
        alias="includeDeleted",
        description="True also lists experiences that have been deleted.",
    ),
]


@router.post(
    "",
    summary="Create an experience",
    status_code=status.HTTP_201_CREATED,
    response_description="The new experience",
    responses=problems(s404=NO_ORGANIZATION),
)
async def create_experience(
    principal: CallerInOrganization, body: ExperienceCreate
) -> Experience:
    """Create an experience in the organization, owned by the caller.

    An experience starts empty. Add its documents as items.
    """
    return await experiences.create_experience(principal, body)


@router.get(
    "",
    summary="List experiences",
    response_description="One page of experiences, newest first",
    responses=problems(s400=BAD_PAGE_TOKEN, s404=NO_ORGANIZATION),
)
async def list_experiences(
    principal: CallerInOrganization,
    max_page_size: MaxPageSize = 0,
    page_token: PageToken = None,
    include_deleted: IncludeDeleted = False,
) -> ExperiencePage:
    """List the organization's experiences, newest first.

    Deleted experiences are left out unless `includeDeleted` is true. The
    list has ended when `nextPageToken` is `null`.
    """
    return await experiences.list_experiences(
        principal,
        page_size=page_size(max_page_size),
        page_token=page_token,
        include_deleted=include_deleted,
    )


@router.get(
    "/{experience}",
    summary="Read an experience",
    response_description="The experience",
    responses=problems(s404=NO_EXPERIENCE),
)
async def get_experience(
    principal: CallerInOrganization, experience: ExperienceId
) -> Experience:
    """Read one experience. A deleted experience is returned, with `deleted` true."""
    return await experiences.get_experience(principal, experience)


@router.delete(
    "/{experience}",
    summary="Delete an experience",
    response_description="The experience, with `deleted` true",
    responses=problems(
        s404=NO_EXPERIENCE,
        s412="The experience is already deleted. Code `EXPERIENCE_ALREADY_DELETED`.",
    ),
)
async def delete_experience(
    principal: CallerInOrganization, experience: ExperienceId
) -> Experience:
    """Delete an experience, and return it.

    A deleted experience can still be read, is listed when `includeDeleted`
    is true, and can be restored. Its items cannot be reached while it is
    deleted. Its items, their text and their uploaded files stay stored.
    """
    return await experiences.delete_experience(principal, experience)


@router.post(
    "/{experience}:undelete",
    summary="Restore a deleted experience",
    response_description="The experience, with `deleted` false",
    responses=problems(
        s404=NO_EXPERIENCE,
        s412="The experience is not deleted. Code `EXPERIENCE_NOT_DELETED`.",
    ),
)
async def undelete_experience(
    principal: CallerInOrganization, experience: ExperienceId
) -> Experience:
    """Restore a deleted experience, and return it.

    Its items are as they were when it was deleted, and can be reached again.
    """
    return await experiences.undelete_experience(principal, experience)
