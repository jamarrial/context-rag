"""A long-running piece of work that a caller follows to its end."""

from datetime import datetime
from uuid import UUID

from app.domain.base import ApiModel
from app.domain.states import OperationKind, OperationStatus


class OperationError(ApiModel):
    """Why an operation failed."""

    code: str
    """A stable name for the reason, such as `unreadable` or `interrupted`."""

    detail: str
    """One sentence a person can act on."""


class Operation(ApiModel):
    """The state of one long-running piece of work."""

    id: UUID
    """The operation's id."""

    kind: OperationKind
    """What the operation does. `ingest` reads an uploaded file and makes it searchable."""

    status: OperationStatus
    """`pending` until it starts, `running` while it works, then `succeeded` or `failed`."""

    item_id: UUID | None
    """The item the operation works on."""

    error: OperationError | None = None
    """Why it failed. Present only when `status` is `failed`."""

    created_at: datetime
    """When the operation was created."""

    started_at: datetime | None
    """When the work started."""

    finished_at: datetime | None
    """When the work ended, whether it succeeded or failed."""
