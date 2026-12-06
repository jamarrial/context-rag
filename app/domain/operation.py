"""A long-running piece of work that a caller follows to its end."""

from datetime import datetime
from uuid import UUID

from app.domain.base import ApiModel
from app.domain.states import OperationErrorCode, OperationKind, OperationStatus


class OperationError(ApiModel):
    """Why an operation failed."""

    code: OperationErrorCode
    """The reason. `unreadable`, `too_many_pages`, `no_text` and `unsupported_type` are about the file. `interrupted` means the application stopped first. The others are faults on the server."""

    detail: str
    """One sentence a person can act on."""


class Operation(ApiModel):
    """The state of one long-running piece of work."""

    id: UUID
    """The id to ask for this operation by."""

    kind: OperationKind
    """What the operation does. `ingest` reads an uploaded file and makes it searchable."""

    status: OperationStatus
    """`pending` until it starts, `running` while it works, then `succeeded` or `failed`."""

    item_id: UUID | None
    """The item the operation works on."""

    error: OperationError | None = None
    """Why it failed. `null` unless `status` is `failed`."""

    created_at: datetime
    """When the operation was created."""

    started_at: datetime | None
    """When the work started."""

    finished_at: datetime | None
    """When the work ended, whether it succeeded or failed."""
