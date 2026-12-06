"""Read a long-running operation, and close the ones a restart interrupted."""

from uuid import UUID

from app.db import repositories
from app.db.engine import session_factory
from app.db.models import Operation as OperationRow
from app.domain.errors import NotFoundError
from app.domain.operation import Operation, OperationError
from app.domain.principal import Principal
from app.domain.states import OperationErrorCode, OperationKind, OperationStatus

INTERRUPTED = OperationErrorCode.INTERRUPTED
INTERRUPTED_DETAIL = (
    "The application stopped before this finished. Upload the file again."
)


def to_operation(row: OperationRow) -> Operation:
    """Turn a stored operation into the form the API returns."""
    return Operation(
        id=row.id,
        kind=OperationKind(row.kind),
        status=OperationStatus(row.status),
        item_id=row.item_id,
        error=(
            OperationError(
                code=OperationErrorCode(row.error_code), detail=row.error_detail or ""
            )
            if row.error_code
            else None
        ),
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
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
    return to_operation(row)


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
            session,
            code=INTERRUPTED,
            detail=INTERRUPTED_DETAIL,
        )
        await session.commit()
    return count
