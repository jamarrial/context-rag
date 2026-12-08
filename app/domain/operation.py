"""A long-running operation: work that finishes after its request has been answered."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from app.domain.base import AS_STRING, ApiModel
from app.domain.item import Item
from app.domain.states import OperationErrorCode, OperationState, OperationType


class OperationError(ApiModel):
    """Why an operation failed."""

    code: Annotated[OperationErrorCode, AS_STRING]
    """The reason: `UNSUPPORTED_TYPE`, `TOO_LARGE`, `TOO_MANY_PAGES`, `UNREADABLE`, `MODELS_MISSING`, `NO_TEXT`, `EMBEDDING_FAILED`, `INTERRUPTED` or `INTERNAL_ERROR`. `UNSUPPORTED_TYPE`, `TOO_LARGE`, `TOO_MANY_PAGES`, `UNREADABLE` and `NO_TEXT` are about the file. `INTERRUPTED` means the application stopped first. The others are faults on the server."""

    message: str
    """One sentence a person can act on."""

    details: dict[str, Any] | None = None
    """More about the failure, when there is more to say. `null` otherwise."""


class OperationMetadata(ApiModel):
    """What an operation is doing, and how far it has come."""

    type: Annotated[OperationType, AS_STRING]
    """What the operation does. `INGEST` reads an uploaded file and makes it searchable."""

    item_id: UUID | None
    """The item the operation works on. An `INGEST` operation always has one. `null` for a type of operation that works on no item."""

    state: Annotated[OperationState, AS_STRING]
    """`PENDING` until the work starts, `RUNNING` while it goes on, then `SUCCEEDED` or `FAILED`."""

    create_time: datetime
    """When the operation was created."""

    start_time: datetime | None
    """When the work started. `null` before."""

    end_time: datetime | None
    """When the work ended, whether it succeeded or failed. `null` before."""


class Operation(ApiModel):
    """One long-running piece of work. Ask for it again until `done` is true."""

    id: UUID
    """The id to ask for this operation by."""

    done: bool
    """False while the work is waiting or going on. True once it has ended, whether it succeeded or failed."""

    result: Item | OperationError | None = None
    """`null` until `done` is true. Then the item, if the work succeeded, or an error with a `code` and a `message`, if it failed."""

    metadata: OperationMetadata
    """What the operation is doing and how far it has come."""
