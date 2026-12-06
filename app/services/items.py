"""Upload, read, list and delete the items of an experience."""

from datetime import date
from pathlib import PurePath
from uuid import UUID

from anyio import to_thread
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import repositories
from app.db.blobs import blob_store, content_hash
from app.db.engine import session_factory
from app.db.models import InstanceItem
from app.db.models import Operation as OperationRow
from app.domain.errors import (
    NotFoundError,
    RefusedError,
    TooLargeError,
    UnsupportedTypeError,
)
from app.domain.item import Item, ItemDetail, ItemPage, Upload
from app.domain.limits import INGEST_LIMITS, IngestLimits
from app.domain.paging import Cursor
from app.domain.principal import Principal
from app.domain.profile import DocumentProfile
from app.domain.states import ItemStatus, OperationStatus
from app.retrieval.parsing import MEDIA_TYPES, ParseError, file_type
from app.services.operations import to_operation

RERUN = frozenset({OperationStatus.FAILED})


def _to_item(row: InstanceItem) -> Item:
    return Item.model_validate(row, from_attributes=True)


async def _require_experience(
    session: AsyncSession, principal: Principal, experience_id: UUID
) -> None:
    if (
        await repositories.get_experience(session, principal.org_id, experience_id)
        is None
    ):
        raise NotFoundError("experience")


async def upload_item(
    principal: Principal,
    experience_id: UUID,
    *,
    filename: str,
    data: bytes,
    item_date: date | None = None,
    limits: IngestLimits = INGEST_LIMITS,
) -> tuple[Upload, bool]:
    """Store an uploaded file as an item and create the operation that reads it.

    The same bytes uploaded to the same experience again return the item that
    already holds them. Nothing new starts unless that item's last operation
    failed, in which case a new operation is created for the same item.

    Args:
        principal: The caller.
        experience_id: The experience the file belongs to.
        filename: The name the file was uploaded under. Its extension decides
            the file type.
        data: The bytes of the file.
        item_date: The date the information refers to, if the caller knows it.
        limits: The size limit.

    Returns:
        The item with its operation, and whether the caller must start the
        operation by calling ``run_ingest`` with its id.

    Raises:
        NotFoundError: There is no such experience, or it has been deleted.
        UnsupportedTypeError: The file is not a PDF, DOCX, Markdown or text file.
        TooLargeError: The file is over the size limit.
        RefusedError: The file is empty. Code ``empty_file``.
    """
    name = PurePath(filename).name or "file"
    try:
        kind = file_type(name)
    except ParseError as error:
        raise UnsupportedTypeError(error.code, error.detail) from error
    if not data:
        raise RefusedError("empty_file", "The file is empty.")
    if len(data) > limits.max_upload_bytes:
        raise TooLargeError(
            "too_large",
            f"The file is {len(data)} bytes. The limit is "
            f"{limits.max_upload_bytes} bytes.",
        )
    digest = content_hash(data)
    async with session_factory()() as session:
        await _require_experience(session, principal, experience_id)
        existing = await repositories.item_by_hash(session, experience_id, digest)
        if existing is None:
            await to_thread.run_sync(blob_store().put, data)
            item = InstanceItem(
                experience_id=experience_id,
                org_id=principal.org_id,
                title=name[:500],
                source_uri=f"blob:{digest}",
                content_hash=digest,
                media_type=MEDIA_TYPES[kind],
                size_bytes=len(data),
                item_date=item_date,
            )
            session.add(item)
            try:
                await session.flush()
            except IntegrityError:
                # Another upload of the same bytes won the race.
                await session.rollback()
                existing = await repositories.item_by_hash(
                    session, experience_id, digest
                )
                if existing is None:
                    raise
        if existing is not None:
            item = existing
            last = await repositories.latest_operation(session, item.id)
            if last is not None and OperationStatus(last.status) not in RERUN:
                return Upload(item=_to_item(item), operation=to_operation(last)), False
            await to_thread.run_sync(blob_store().put, data)
            item.status = ItemStatus.PENDING
        operation = OperationRow(org_id=principal.org_id, item_id=item.id)
        session.add(operation)
        await session.commit()
        await session.refresh(item)
        await session.refresh(operation)
    return Upload(item=_to_item(item), operation=to_operation(operation)), True


async def get_item(
    principal: Principal, experience_id: UUID, item_id: UUID
) -> ItemDetail:
    """Return one item with its document's profile.

    Raises:
        NotFoundError: There is no such experience or no such item in it.
    """
    async with session_factory()() as session:
        await _require_experience(session, principal, experience_id)
        row = await repositories.get_item(
            session, principal.org_id, experience_id, item_id
        )
    if row is None:
        raise NotFoundError("item")
    return ItemDetail(
        **_to_item(row).model_dump(),
        profile=DocumentProfile.model_validate(row.profile) if row.profile else None,
    )


async def list_items(
    principal: Principal, experience_id: UUID, *, page_size: int, page_token: str | None
) -> ItemPage:
    """Return one page of an experience's items, newest first.

    Raises:
        NotFoundError: There is no such experience, or it has been deleted.
        RefusedError: ``page_token`` was not returned by this API.
    """
    after = Cursor.decode(page_token) if page_token else None
    async with session_factory()() as session:
        await _require_experience(session, principal, experience_id)
        rows = await repositories.list_items(
            session, principal.org_id, experience_id, limit=page_size + 1, after=after
        )
    page = rows[:page_size]
    more = len(rows) > page_size
    return ItemPage(
        items=[_to_item(row) for row in page],
        next_page_token=(
            Cursor(created_at=page[-1].created_at, id=page[-1].id).encode()
            if more
            else None
        ),
    )


async def delete_item(principal: Principal, experience_id: UUID, item_id: UUID) -> None:
    """Delete an item, its chunks and its operations.

    The uploaded file and its stored parse are deleted too, unless another
    item holds the same bytes.

    Raises:
        NotFoundError: There is no such experience or no such item in it.
    """
    async with session_factory()() as session:
        await _require_experience(session, principal, experience_id)
        row = await repositories.get_item(
            session, principal.org_id, experience_id, item_id
        )
        if row is None:
            raise NotFoundError("item")
        digest = row.content_hash
        await session.delete(row)
        await session.flush()
        still_used = await repositories.items_with_hash(session, digest)
        await session.commit()
    if not still_used:
        await to_thread.run_sync(blob_store().delete, digest)
