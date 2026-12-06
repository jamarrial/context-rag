"""The route that reports on a long-running operation."""

from fastapi import APIRouter

from app.api.deps import Caller, OperationId
from app.api.responses import problems
from app.domain.operation import Operation
from app.services import operations

router = APIRouter(prefix="/v1/operations", tags=["operations"])


@router.get(
    "/{op}",
    summary="Read an operation",
    response_description="The operation and its state",
    responses=problems(s404="No such operation."),
)
async def get_operation(principal: Caller, op: OperationId) -> Operation:
    """Read the state of one operation, such as the reading of an uploaded file.

    Ask again until `status` is `succeeded` or `failed`. A failed operation
    carries an `error` with a code and a sentence on what to do.
    """
    return await operations.get_operation(principal, op)
