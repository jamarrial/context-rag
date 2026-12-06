"""Create, read, list and delete experiences."""

from uuid import UUID

from app.db import repositories
from app.db.engine import session_factory
from app.db.models import Experience as ExperienceRow
from app.domain.errors import NotFoundError
from app.domain.experience import Experience, ExperienceCreate, ExperiencePage
from app.domain.paging import Cursor
from app.domain.principal import Principal
from app.domain.states import ExperienceStatus


async def organization_id(slug: str) -> UUID | None:
    """Return the id of the organization with this slug, if there is one."""
    async with session_factory()() as session:
        organization = await repositories.organization_by_slug(session, slug)
    return organization.id if organization else None


async def create_experience(
    principal: Principal, request: ExperienceCreate
) -> Experience:
    """Create an experience owned by the caller, in the caller's organization."""
    async with session_factory()() as session:
        row = ExperienceRow(
            org_id=principal.org_id,
            owner_user_id=principal.user_id,
            experience_type=request.experience_type,
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return Experience.model_validate(row, from_attributes=True)


async def get_experience(principal: Principal, experience_id: UUID) -> Experience:
    """Return one experience of the caller's organization.

    Raises:
        NotFoundError: There is no such experience, or it has been deleted.
    """
    async with session_factory()() as session:
        row = await repositories.get_experience(
            session, principal.org_id, experience_id
        )
    if row is None:
        raise NotFoundError("experience")
    return Experience.model_validate(row, from_attributes=True)


async def list_experiences(
    principal: Principal, *, page_size: int, page_token: str | None
) -> ExperiencePage:
    """Return one page of the organization's experiences, newest first.

    Deleted experiences are left out.

    Raises:
        RefusedError: ``page_token`` was not returned by this API.
    """
    after = Cursor.decode(page_token) if page_token else None
    async with session_factory()() as session:
        rows = await repositories.list_experiences(
            session, principal.org_id, limit=page_size + 1, after=after
        )
    page = rows[:page_size]
    more = len(rows) > page_size
    return ExperiencePage(
        experiences=[
            Experience.model_validate(row, from_attributes=True) for row in page
        ],
        next_page_token=(
            Cursor(created_at=page[-1].created_at, id=page[-1].id).encode()
            if more
            else None
        ),
    )


async def delete_experience(principal: Principal, experience_id: UUID) -> None:
    """Mark an experience as deleted.

    From then on it is absent from lists, and every call that names it finds
    nothing. Its items, their chunks and their files stay stored.

    Raises:
        NotFoundError: There is no such experience, or it is already deleted.
    """
    async with session_factory()() as session:
        row = await repositories.get_experience(
            session, principal.org_id, experience_id
        )
        if row is None:
            raise NotFoundError("experience")
        row.status = ExperienceStatus.DELETED
        row.deleted_at = repositories.now()
        await session.commit()
