"""Who is calling, and the path parameters routes share."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Path

from app.domain.errors import NotFoundError
from app.domain.principal import FIXED_PRINCIPAL, Principal
from app.services import experiences

OrgSlug = Annotated[
    str,
    Path(
        description="The organization's short name. The one organization is `default`."
    ),
]
ExperienceId = Annotated[
    UUID, Path(description="The `id` returned when the experience was created.")
]
ItemId = Annotated[
    UUID, Path(description="The `item.id` returned when the file was uploaded.")
]
OperationId = Annotated[
    UUID,
    Path(description="The `operation.id` returned when the file was uploaded."),
]


async def caller() -> Principal:
    """Return who is calling.

    There is no sign-in: every caller is the one fixed user.
    """
    return FIXED_PRINCIPAL


async def caller_in_org(
    org: OrgSlug, principal: Annotated[Principal, Depends(caller)]
) -> Principal:
    """Return the caller, after checking the organization in the route.

    Raises:
        NotFoundError: The route names no organization, or one the caller is
            not in. Code ``organization_not_found``.
    """
    if await experiences.organization_id(org) != principal.org_id:
        raise NotFoundError("organization")
    return principal


Caller = Annotated[Principal, Depends(caller)]
CallerInOrg = Annotated[Principal, Depends(caller_in_org)]
