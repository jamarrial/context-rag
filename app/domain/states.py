"""The fixed sets of values that tables and API models share."""

from enum import StrEnum


class ExperienceStatus(StrEnum):
    """Where an experience is in its life."""

    ACTIVE = "active"
    DELETED = "deleted"


class ItemKind(StrEnum):
    """What an item of an experience is."""

    DOCUMENT = "document"
    TABLE = "table"


class ItemStatus(StrEnum):
    """How far an item's ingest has come."""

    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class OperationKind(StrEnum):
    """What a long-running operation does."""

    INGEST = "ingest"


class OperationStatus(StrEnum):
    """The state of a long-running operation."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


def values(kind: type[StrEnum]) -> str:
    """Return the members of ``kind`` as a quoted SQL list, for a check constraint."""
    return ", ".join(f"'{member.value}'" for member in kind)
