"""Upload, read, list and delete the items of an experience, and read a profile."""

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
from app.domain.item import Item, ItemPage
from app.domain.limits import INGEST_LIMITS, IngestLimits
from app.domain.operation import Operation
from app.domain.paging import Cursor
from app.domain.principal import Principal
from app.domain.profile import PROFILE_SCHEMA_VERSION, DocumentProfile
from app.domain.states import ItemState, OperationErrorCode, OperationState
from app.retrieval.parsing import MEDIA_TYPES, ParseError, file_type
from app.services.operations import INTERRUPTED_MESSAGE, to_item, to_operation

TITLE_LENGTH = 500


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
    state = OperationState(operation.state)
    if state == OperationState.SUCCEEDED:
        return True
    if state == OperationState.FAILED:
        return False
    age = repositories.now() - operation.create_time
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
) -> tuple[Operation, bool]:
    """Store an uploaded file as an item and return the operation that reads it.

    The same bytes uploaded to the same experience again return the operation
    of the item that already holds them, and nothing new starts. Two cases start a new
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
        The operation, which names its item in its metadata, and whether the
        operation is new.

    Raises:
        NotFoundError: There is no such experience, or it has been deleted.
        UnsupportedTypeError: The file is not a PDF, DOCX, Markdown or text file.
        TooLargeError: The file is over the size limit.
        RefusedError: The file is empty. Code ``EMPTY_FILE``.
    """
    title = _title(filename)
    try:
        kind = file_type(title)
    except ParseError as error:
        raise UnsupportedTypeError(error.code, error.detail) from error
    if not data:
        raise RefusedError("EMPTY_FILE", "The file is empty.")
    if len(data) > limits.max_upload_bytes:
        raise TooLargeError(
            "TOO_LARGE",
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
                return to_operation(last, item), False
            if last is not None and last.state != OperationState.FAILED:
                last.state = OperationState.FAILED
                last.error_code = OperationErrorCode.INTERRUPTED
                last.error_message = INTERRUPTED_MESSAGE
                last.end_time = repositories.now()
            # The new upload may correct the name the first one had.
            item.title = title
            item.media_type = MEDIA_TYPES[kind]
            item.item_date = item_date
            item.state = ItemState.PENDING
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
    return to_operation(operation, item), True


async def get_item(principal: Principal, experience_id: UUID, item_id: UUID) -> Item:
    """Return one item of an experience.

    Raises:
        NotFoundError: There is no such experience, it is deleted, or it has no
            such item.
    """
    async with session_factory()() as session:
        await _require_experience(session, principal, experience_id)
        row = await repositories.get_item(
            session, principal.org_id, experience_id, item_id
        )
    if row is None:
        raise NotFoundError("item")
    return to_item(row)


async def get_profile(
    principal: Principal, experience_id: UUID, item_id: UUID
) -> DocumentProfile:
    """Return the profile of an item's document.

    Raises:
        NotFoundError: There is no such experience or item, with the code of
            whichever is missing. Code ``PROFILE_NOT_FOUND`` when the item has
            no profile yet, or its profile was stored in an older form than
            this code reads.
    """
    async with session_factory()() as session:
        await _require_experience(session, principal, experience_id)
        row = await repositories.get_item(
            session, principal.org_id, experience_id, item_id
        )
    if row is None:
        raise NotFoundError("item")
    if not row.profile or row.profile_schema_version != PROFILE_SCHEMA_VERSION:
        raise NotFoundError("profile")
    return DocumentProfile.model_validate(row.profile)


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
        results=[to_item(row) for row in page],
        next_page_token=(
            Cursor(create_time=page[-1].create_time, id=page[-1].id).encode()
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
