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


class OperationErrorCode(StrEnum):
    """Why an operation failed."""

    UNSUPPORTED_TYPE = "unsupported_type"
    TOO_LARGE = "too_large"
    TOO_MANY_PAGES = "too_many_pages"
    UNREADABLE = "unreadable"
    MODELS_MISSING = "models_missing"
    NO_TEXT = "no_text"
    EMBEDDING_FAILED = "embedding_failed"
    INTERRUPTED = "interrupted"
    INTERNAL_ERROR = "internal_error"


def values(kind: type[StrEnum]) -> str:
    """Return the members of ``kind`` as a quoted SQL list, for a check constraint."""
    return ", ".join(f"'{member.value}'" for member in kind)
