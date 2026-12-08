"""Create, read, list, delete and restore experiences."""

from uuid import UUID

from app.db import repositories
from app.db.engine import session_factory
from app.db.models import Experience as ExperienceRow
from app.domain.errors import NotFoundError, PreconditionFailedError
from app.domain.experience import Experience, ExperienceCreate, ExperiencePage
from app.domain.paging import Cursor
from app.domain.principal import Principal


def _to_experience(row: ExperienceRow) -> Experience:
    return Experience.model_validate(row, from_attributes=True)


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
    return _to_experience(row)


async def get_experience(principal: Principal, experience_id: UUID) -> Experience:
    """Return one experience of the caller's organization, deleted or not.

    Raises:
        NotFoundError: There is no such experience.
    """
    async with session_factory()() as session:
        row = await repositories.get_experience(
            session, principal.org_id, experience_id, include_deleted=True
        )
    if row is None:
        raise NotFoundError("experience")
    return _to_experience(row)


async def list_experiences(
    principal: Principal,
    *,
    page_size: int,
    page_token: str | None,
    include_deleted: bool = False,
) -> ExperiencePage:
    """Return one page of the organization's experiences, newest first.

    Args:
        principal: The caller.
        page_size: The most experiences to return.
        page_token: The token of the previous page, or None for the first.
        include_deleted: True also lists experiences that have been deleted.

    Raises:
        RefusedError: ``page_token`` was not returned by this API, or is too old.
    """
    after = Cursor.decode(page_token) if page_token else None
    async with session_factory()() as session:
        rows = await repositories.list_experiences(
            session,
            principal.org_id,
            limit=page_size + 1,
            after=after,
            include_deleted=include_deleted,
        )
    page = rows[:page_size]
    more = len(rows) > page_size
    return ExperiencePage(
        results=[_to_experience(row) for row in page],
        next_page_token=(
            Cursor(create_time=page[-1].create_time, id=page[-1].id).encode()
            if more
            else None
        ),
    )


async def delete_experience(principal: Principal, experience_id: UUID) -> Experience:
    """Mark an experience as deleted, and return it.

    A deleted experience can still be read, and is listed when asked for. Its
    items cannot be reached until it is restored. Its items, their chunks and
    their files stay stored.

    Raises:
        NotFoundError: There is no such experience.
        PreconditionFailedError: The experience is already deleted. Code
            ``EXPERIENCE_ALREADY_DELETED``.
    """
    async with session_factory()() as session:
        row = await repositories.get_experience(
            session, principal.org_id, experience_id, include_deleted=True, lock=True
        )
        if row is None:
            raise NotFoundError("experience")
        if row.deleted:
            raise PreconditionFailedError(
                "EXPERIENCE_ALREADY_DELETED", "The experience is already deleted."
            )
        row.deleted = True
        row.delete_time = repositories.now()
        await session.commit()
        await session.refresh(row)
    return _to_experience(row)


async def undelete_experience(principal: Principal, experience_id: UUID) -> Experience:
    """Restore a deleted experience, and return it. Its items are as they were.

    Raises:
        NotFoundError: There is no such experience.
        PreconditionFailedError: The experience is not deleted. Code
            ``EXPERIENCE_NOT_DELETED``.
    """
    async with session_factory()() as session:
        row = await repositories.get_experience(
            session, principal.org_id, experience_id, include_deleted=True, lock=True
        )
        if row is None:
            raise NotFoundError("experience")
        if not row.deleted:
            raise PreconditionFailedError(
                "EXPERIENCE_NOT_DELETED", "The experience is not deleted."
            )
        row.deleted = False
        row.delete_time = None
        await session.commit()
        await session.refresh(row)
    return _to_experience(row)
