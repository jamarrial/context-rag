"""Upload, read, list and delete the items of an experience."""

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import PurePath
from uuid import UUID

from anyio import to_thread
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
from app.domain.profile import PROFILE_SCHEMA_VERSION, DocumentProfile
from app.domain.states import ItemStatus, OperationErrorCode, OperationStatus
from app.retrieval.parsing import MEDIA_TYPES, ParseError, file_type
from app.services.operations import INTERRUPTED_DETAIL, to_operation

TITLE_LENGTH = 500


def _to_item(row: InstanceItem) -> Item:
    return Item.model_validate(row, from_attributes=True)


def _title(filename: str) -> str:
    """Return the file's name, cut to fit its column with the extension kept."""
    name = PurePath(filename).name or "file"
    if len(name) <= TITLE_LENGTH:
        return name
    suffix = PurePath(name).suffix
    return f"{name[: TITLE_LENGTH - len(suffix)]}{suffix}"


async def _require_experience(
    session: AsyncSession, principal: Principal, experience_id: UUID
) -> None:
    if (
        await repositories.get_experience(session, principal.org_id, experience_id)
        is None
    ):
        raise NotFoundError("experience")


def _finished_or_alive(operation: OperationRow, limits: IngestLimits) -> bool:
    """Say whether an operation needs no new run: it succeeded, or is still young."""
    status = OperationStatus(operation.status)
    if status == OperationStatus.SUCCEEDED:
        return True
    if status == OperationStatus.FAILED:
        return False
    age = repositories.now() - operation.created_at
    return age < timedelta(seconds=limits.operation_stale_s)


async def upload_item(
    principal: Principal,
    experience_id: UUID,
    *,
    filename: str,
    data: bytes,
    item_date: date | None = None,
    schedule: Callable[[UUID], object] | None = None,
    limits: IngestLimits = INGEST_LIMITS,
) -> tuple[Upload, bool]:
    """Store an uploaded file as an item and create the operation that reads it.

    The same bytes uploaded to the same experience again return the item that
    already holds them, and nothing new starts. Two cases start a new
    operation for that same item, and take its name and date from the new
    upload: its last operation failed, or its last operation has been
    unfinished for longer than ``limits.operation_stale_s``.

    Args:
        principal: The caller.
        experience_id: The experience the file belongs to.
        filename: The name the file was uploaded under. Its extension decides
            the file type.
        data: The bytes of the file.
        item_date: The date the information refers to, if the caller knows it.
        schedule: Called with the id of a new operation once it is stored, to
            start ``run_ingest`` for it. Without it, the caller starts it.
        limits: The size limit, and how long an operation may stay unfinished.

    Returns:
        The item with its operation, and whether a new operation was created.

    Raises:
        NotFoundError: There is no such experience, or it has been deleted.
        UnsupportedTypeError: The file is not a PDF, DOCX, Markdown or text file.
        TooLargeError: The file is over the size limit.
        RefusedError: The file is empty. Code ``empty_file``.
    """
    title = _title(filename)
    try:
        kind = file_type(title)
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
    org_id = principal.org_id
    async with session_factory()() as session:
        await _require_experience(session, principal, experience_id)
        # From here to the commit, no other upload or delete of these bytes runs.
        await repositories.lock_content_hash(session, digest)
        item = await repositories.item_by_hash(
            session, org_id, experience_id, digest, lock=True
        )
        if item is not None:
            last = await repositories.latest_operation(session, org_id, item.id)
            if last is not None and _finished_or_alive(last, limits):
                return Upload(item=_to_item(item), operation=to_operation(last)), False
            if last is not None and last.status != OperationStatus.FAILED:
                last.status = OperationStatus.FAILED
                last.error_code = OperationErrorCode.INTERRUPTED
                last.error_detail = INTERRUPTED_DETAIL
                last.finished_at = repositories.now()
            # The new upload may correct the name the first one had.
            item.title = title
            item.media_type = MEDIA_TYPES[kind]
            item.item_date = item_date
            item.status = ItemStatus.PENDING
        else:
            item = InstanceItem(
                experience_id=experience_id,
                org_id=org_id,
                title=title,
                source_uri=f"blob:{digest}",
                content_hash=digest,
                media_type=MEDIA_TYPES[kind],
                size_bytes=len(data),
                item_date=item_date,
            )
            session.add(item)
            await session.flush()
        await to_thread.run_sync(blob_store().put, data)
        operation = OperationRow(org_id=org_id, item_id=item.id)
        session.add(operation)
        await session.commit()
        await session.refresh(item)
        await session.refresh(operation)
    if schedule is not None:
        schedule(operation.id)
    return Upload(item=_to_item(item), operation=to_operation(operation)), True


async def get_item(
    principal: Principal, experience_id: UUID, item_id: UUID
) -> ItemDetail:
    """Return one item with its document's profile.

    A profile stored in an older shape than this code reads is left out.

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
    current = row.profile and row.profile_schema_version == PROFILE_SCHEMA_VERSION
    return ItemDetail(
        **_to_item(row).model_dump(),
        profile=DocumentProfile.model_validate(row.profile) if current else None,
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
    item holds the same bytes. An ingest that is still running for the item
    stores nothing and removes what it wrote.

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
        # No upload of the same bytes runs between the count and the commit.
        await repositories.lock_content_hash(session, digest)
        await session.delete(row)
        await session.flush()
        if not await repositories.items_with_hash(session, digest):
            await to_thread.run_sync(blob_store().delete, digest)
        await session.commit()
