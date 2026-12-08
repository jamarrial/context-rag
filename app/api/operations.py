"""The route that reports on a long-running operation."""

from fastapi import APIRouter

from app.api.deps import Caller, OperationId
from app.api.responses import problems
from app.domain.operation import Operation
from app.services import operations

router = APIRouter(prefix="/v1/operations", tags=["operations"])


@router.get(
    "/{operation}",
    summary="Read an operation",
    response_description="The operation",
    responses=problems(s404="No such operation. Code `OPERATION_NOT_FOUND`."),
)
async def get_operation(principal: Caller, operation: OperationId) -> Operation:
    """Read one long-running operation, such as the reading of an uploaded file.

    Ask again until `done` is true. `result` is then what the work produced,
    or an error with a `code` and a `message` that says what to do.
    """
    return await operations.get_operation(principal, operation)
