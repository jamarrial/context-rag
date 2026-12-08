"""The fixed sets of values that tables and API models share.

Inside the code each set is an enum. In the API a field that holds one is a
string whose description lists the values, so a value added later does not
break a client that was generated from an older description.
"""

from enum import StrEnum


class ItemType(StrEnum):
    """What an item of an experience is."""

    DOCUMENT = "DOCUMENT"
    TABLE = "TABLE"


class ItemState(StrEnum):
    """How far an item's ingest has come."""

    PENDING = "PENDING"
    READY = "READY"
    FAILED = "FAILED"


class OperationType(StrEnum):
    """What a long-running operation does."""

    INGEST = "INGEST"


class OperationState(StrEnum):
    """The state of a long-running operation."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class OperationErrorCode(StrEnum):
    """Why an operation failed."""

    UNSUPPORTED_TYPE = "UNSUPPORTED_TYPE"
    TOO_LARGE = "TOO_LARGE"
    TOO_MANY_PAGES = "TOO_MANY_PAGES"
    UNREADABLE = "UNREADABLE"
    MODELS_MISSING = "MODELS_MISSING"
    NO_TEXT = "NO_TEXT"
    EMBEDDING_FAILED = "EMBEDDING_FAILED"
    INTERRUPTED = "INTERRUPTED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


def values(members: type[StrEnum]) -> str:
    """Return the members of an enum as a quoted SQL list, for a check constraint."""
    return ", ".join(f"'{member.value}'" for member in members)


def listed(members: type[StrEnum]) -> str:
    """Return the members of an enum as they are written in a description."""
    return ", ".join(f"`{member.value}`" for member in members)
