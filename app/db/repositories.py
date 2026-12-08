"""Every query the application runs. Each function takes the caller's session.

A query on an organization's data always filters on ``org_id``.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Text,
    and_,
    cast,
    delete,
    func,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    TEXT_SEARCH_CONFIG,
    Experience,
    InstanceChunk,
    InstanceItem,
    Operation,
    Organization,
)
from app.domain.paging import Cursor
from app.domain.states import ItemState, OperationState

UNFINISHED = (OperationState.PENDING, OperationState.RUNNING)


def now() -> datetime:
    """Return the current time with its time zone."""
    return datetime.now(UTC)


async def organization_by_slug(session: AsyncSession, slug: str) -> Organization | None:
    """Return the organization with this slug, if there is one."""
    result: Organization | None = await session.scalar(
        select(Organization).where(Organization.slug == slug)
    )
    return result


async def get_experience(
    session: AsyncSession,
    org_id: UUID,
    experience_id: UUID,
    *,
    include_deleted: bool = False,
    lock: bool = False,
) -> Experience | None:
    """Return an experience of the organization.

    Args:
        session: The caller's session.
        org_id: The organization.
        experience_id: The experience.
        include_deleted: True also returns an experience that has been deleted.
        lock: True holds the row until the transaction ends.
    """
    query = select(Experience).where(
        Experience.id == experience_id, Experience.org_id == org_id
    )
    if not include_deleted:
        query = query.where(Experience.deleted.is_(False))
    result: Experience | None = await session.scalar(
        query.with_for_update() if lock else query
    )
    return result


async def list_experiences(
    session: AsyncSession,
    org_id: UUID,
    *,
    limit: int,
    after: Cursor | None,
    include_deleted: bool = False,
) -> list[Experience]:
    """Return the organization's experiences, newest first.

    Args:
        session: The caller's session.
        org_id: The organization.
        limit: The most rows to return.
        after: The last row of the previous page, to continue after it.
        include_deleted: True also returns experiences that have been deleted.
    """
    query = select(Experience).where(Experience.org_id == org_id)
    if not include_deleted:
        query = query.where(Experience.deleted.is_(False))
    if after is not None:
        query = query.where(
            tuple_(Experience.create_time, Experience.id)
            < (after.create_time, after.id)
        )
    rows = await session.scalars(
        query.order_by(Experience.create_time.desc(), Experience.id.desc()).limit(limit)
    )
    return list(rows)


async def get_item(
    session: AsyncSession, org_id: UUID, experience_id: UUID, item_id: UUID
) -> InstanceItem | None:
    """Return one item of an experience."""
    result: InstanceItem | None = await session.scalar(
        select(InstanceItem).where(
            InstanceItem.id == item_id,
            InstanceItem.experience_id == experience_id,
            InstanceItem.org_id == org_id,
        )
    )
    return result


async def item_by_hash(
    session: AsyncSession,
    org_id: UUID,
    experience_id: UUID,
    content_hash: str,
    *,
    lock: bool = False,
) -> InstanceItem | None:
    """Return the item of an experience that holds these exact bytes.

    Args:
        session: The caller's session.
        org_id: The organization.
        experience_id: The experience.
        content_hash: The SHA-256 hash of the bytes.
        lock: True holds the row until the transaction ends, so two callers
            cannot both act on the same item.
    """
    query = select(InstanceItem).where(
        InstanceItem.org_id == org_id,
        InstanceItem.experience_id == experience_id,
        InstanceItem.content_hash == content_hash,
    )
    result: InstanceItem | None = await session.scalar(
        query.with_for_update() if lock else query
    )
    return result


async def lock_content_hash(session: AsyncSession, content_hash: str) -> None:
    """Make every other transaction that names these bytes wait for this one.

    An upload and a delete of the same bytes then never overlap, so a file is
    not removed while another item is being created for it.
    """
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(content_hash, 0)))
    )


async def item_for_update(session: AsyncSession, item_id: UUID) -> InstanceItem | None:
    """Return an item and hold its row until the transaction ends."""
    result: InstanceItem | None = await session.scalar(
        select(InstanceItem).where(InstanceItem.id == item_id).with_for_update()
    )
    return result


async def list_items(
    session: AsyncSession,
    org_id: UUID,
    experience_id: UUID,
    *,
    limit: int,
    after: Cursor | None,
) -> list[InstanceItem]:
    """Return an experience's items, newest first."""
    query = select(InstanceItem).where(
        InstanceItem.experience_id == experience_id, InstanceItem.org_id == org_id
    )
    if after is not None:
        query = query.where(
            tuple_(InstanceItem.create_time, InstanceItem.id)
            < (after.create_time, after.id)
        )
    rows = await session.scalars(
        query.order_by(InstanceItem.create_time.desc(), InstanceItem.id.desc()).limit(
            limit
        )
    )
    return list(rows)


async def items_with_hash(session: AsyncSession, content_hash: str) -> int:
    """Count the items, in any experience, that hold these exact bytes."""
    count: int | None = await session.scalar(
        select(func.count())
        .select_from(InstanceItem)
        .where(InstanceItem.content_hash == content_hash)
    )
    return count or 0


async def latest_operation(
    session: AsyncSession, org_id: UUID, item_id: UUID
) -> Operation | None:
    """Return the newest operation that works on an item."""
    result: Operation | None = await session.scalar(
        select(Operation)
        .where(Operation.item_id == item_id, Operation.org_id == org_id)
        .order_by(Operation.create_time.desc(), Operation.id.desc())
        .limit(1)
    )
    return result


async def get_operation(
    session: AsyncSession, org_id: UUID, operation_id: UUID
) -> Operation | None:
    """Return one operation of the organization."""
    result: Operation | None = await session.scalar(
        select(Operation).where(
            Operation.id == operation_id, Operation.org_id == org_id
        )
    )
    return result


async def fail_unfinished_operations(
    session: AsyncSession, *, code: str, message: str
) -> int:
    """Mark every operation that is pending or running as failed.

    The item each one works on is marked failed too.

    Returns:
        How many operations were marked.
    """
    item_ids = (
        select(Operation.item_id)
        .where(Operation.state.in_(UNFINISHED), Operation.item_id.is_not(None))
        .scalar_subquery()
    )
    await session.execute(
        update(InstanceItem)
        .where(InstanceItem.id.in_(item_ids))
        .values(state=ItemState.FAILED)
    )
    result = await session.execute(
        update(Operation)
        .where(Operation.state.in_(UNFINISHED))
        .values(
            state=OperationState.FAILED,
            error_code=code,
            error_message=message,
            end_time=now(),
        )
        .returning(Operation.id)
    )
    return len(result.all())


async def delete_chunks(session: AsyncSession, org_id: UUID, item_id: UUID) -> None:
    """Delete every chunk of an item."""
    await session.execute(
        delete(InstanceChunk).where(
            InstanceChunk.item_id == item_id, InstanceChunk.org_id == org_id
        )
    )


def _scope(org_id: UUID, experience_id: UUID) -> ColumnElement[bool]:
    return and_(
        InstanceChunk.org_id == org_id, InstanceChunk.experience_id == experience_id
    )


async def vector_candidates(
    session: AsyncSession,
    org_id: UUID,
    experience_id: UUID,
    query_vector: Sequence[float],
    *,
    limit: int,
) -> list[UUID]:
    """Return the chunks of one experience nearest to a vector, nearest first.

    The search is exact: every chunk of the experience is compared.
    """
    rows = await session.scalars(
        select(InstanceChunk.id)
        .where(_scope(org_id, experience_id))
        .order_by(
            InstanceChunk.embedding.cosine_distance(list(query_vector)),
            InstanceChunk.id,
        )
        .limit(limit)
    )
    return list(rows)


async def keyword_candidates(
    session: AsyncSession,
    org_id: UUID,
    experience_id: UUID,
    query: str,
    *,
    limit: int,
) -> list[UUID]:
    """Return the chunks of one experience that share a word with the query.

    A chunk matches when it holds any word of the query, and chunks that hold
    more of them, closer together, come first. Words are compared after
    PostgreSQL's stemming, and common words such as "the" are ignored.
    """
    # plainto_tsquery joins the words with AND. A long query would then match
    # nothing, so the same words are joined with OR.
    any_word = cast(
        func.replace(
            cast(func.plainto_tsquery(TEXT_SEARCH_CONFIG, query), Text), "&", "|"
        ),
        TSQUERY,
    )
    rows = await session.scalars(
        select(InstanceChunk.id)
        .where(
            _scope(org_id, experience_id), InstanceChunk.text_search.op("@@")(any_word)
        )
        .order_by(
            func.ts_rank_cd(InstanceChunk.text_search, any_word).desc(),
            InstanceChunk.id,
        )
        .limit(limit)
    )
    return list(rows)


async def chunks_with_titles(
    session: AsyncSession, org_id: UUID, experience_id: UUID, chunk_ids: Sequence[UUID]
) -> list[tuple[InstanceChunk, str]]:
    """Return chunks of one experience with the title of the item each comes from."""
    if not chunk_ids:
        return []
    rows = await session.execute(
        select(InstanceChunk, InstanceItem.title)
        .join(InstanceItem, InstanceItem.id == InstanceChunk.item_id)
        .where(_scope(org_id, experience_id), InstanceChunk.id.in_(chunk_ids))
    )
    return [(chunk, title) for chunk, title in rows.all()]
