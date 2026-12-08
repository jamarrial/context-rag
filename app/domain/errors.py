"""What a service raises when it cannot do what was asked.

Each error carries a stable ``code`` a program can branch on and a ``detail``
a person can read. The API turns each class into its own HTTP status.
"""


class DomainError(Exception):
    """A request cannot be carried out, for a reason the caller can act on."""

    def __init__(self, code: str, detail: str) -> None:
        """Record the reason.

        Args:
            code: A stable, machine-readable name for the reason, in upper case.
            detail: One sentence for a person.
        """
        super().__init__(detail)
        self.code = code
        self.detail = detail


class NotFoundError(DomainError):
    """The thing named in the request does not exist for this caller."""

    def __init__(self, what: str) -> None:
        """Name what is missing, in lower case, such as ``experience``."""
        super().__init__(
            f"{what.upper()}_NOT_FOUND", f"No such {what.replace('_', ' ')}."
        )


class RefusedError(DomainError):
    """The request is understood and is not acceptable as it stands."""


class TooLargeError(RefusedError):
    """An upload is larger than the limit."""


class UnsupportedTypeError(RefusedError):
    """An upload is not one of the accepted file types."""


class PreconditionFailedError(DomainError):
    """The thing is not in the state the request needs it to be in."""
