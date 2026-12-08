"""Read a long-running operation, and close the ones a restart interrupted."""

from uuid import UUID

from app.db import repositories
from app.db.engine import session_factory
from app.db.models import InstanceItem
from app.db.models import Operation as OperationRow
from app.domain.errors import NotFoundError
from app.domain.item import Item
from app.domain.operation import Operation, OperationError, OperationMetadata
from app.domain.principal import Principal
from app.domain.states import OperationErrorCode, OperationState, OperationType

INTERRUPTED = OperationErrorCode.INTERRUPTED
INTERRUPTED_MESSAGE = (
    "The application stopped before this finished. Upload the file again."
)
ENDED = frozenset({OperationState.SUCCEEDED, OperationState.FAILED})


def to_item(row: InstanceItem) -> Item:
    """Turn a stored item into the form the API returns."""
    return Item.model_validate(row, from_attributes=True)


def to_operation(row: OperationRow, item: InstanceItem | None) -> Operation:
    """Turn a stored operation into the form the API returns.

    ``done`` and ``result`` are worked out from the stored state: nothing but
    the state, the times and the error is stored for an operation.

    Args:
        row: The stored operation.
        item: The item it works on. Its ``result`` once the operation succeeded.
    """
    state = OperationState(row.state)
    result: Item | OperationError | None = None
    if state == OperationState.SUCCEEDED and item is not None:
        result = to_item(item)
    elif state == OperationState.FAILED:
        result = OperationError(
            code=OperationErrorCode(
                row.error_code or OperationErrorCode.INTERNAL_ERROR
            ),
            message=row.error_message or "",
        )
    return Operation(
        id=row.id,
        done=state in ENDED,
        result=result,
        metadata=OperationMetadata(
            type=OperationType(row.type),
            item_id=row.item_id,
            state=state,
            create_time=row.create_time,
            start_time=row.start_time,
            end_time=row.end_time,
        ),
    )


async def get_operation(principal: Principal, operation_id: UUID) -> Operation:
    """Return one operation of the caller's organization.

    Raises:
        NotFoundError: There is no such operation.
    """
    async with session_factory()() as session:
        row = await repositories.get_operation(session, principal.org_id, operation_id)
        if row is None:
            raise NotFoundError("operation")
        item = await session.get(InstanceItem, row.item_id) if row.item_id else None
    return to_operation(row, item)


async def fail_interrupted_operations() -> int:
    """Mark every operation left pending or running as failed.

    Work runs inside the API process, so an operation that was not finished
    when the process stopped will never finish. Call this when the process
    starts. The caller uploads the same file again to retry.

    Returns:
        How many operations were marked.
    """
    async with session_factory()() as session:
        count = await repositories.fail_unfinished_operations(
            session, code=INTERRUPTED, message=INTERRUPTED_MESSAGE
        )
        await session.commit()
    return count
