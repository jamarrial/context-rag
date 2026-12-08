"""Opaque page tokens for lists that are read newest first.

A token is encrypted, so a caller cannot read or build one, and it stops
working after a set time. The key is made when the process starts: a token
from one run of the application is not accepted by the next.
"""

from datetime import datetime
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict

from app.domain.errors import RefusedError
from app.domain.limits import PAGING_LIMITS

_fernet = Fernet(Fernet.generate_key())


def reset_key() -> None:
    """Replace the key. Every token made before stops working."""
    global _fernet
    _fernet = Fernet(Fernet.generate_key())


def page_size(max_page_size: int | None) -> int:
    """Return how many results a page holds for the size a caller asked for.

    No size, or zero, gives the default. A size over the limit gives the limit.
    """
    if not max_page_size:
        return PAGING_LIMITS.default_page_size
    return min(max_page_size, PAGING_LIMITS.max_page_size)


class Cursor(BaseModel):
    """The last row of a page: where the next page starts after."""

    model_config = ConfigDict(frozen=True)

    create_time: datetime
    id: UUID

    def encode(self) -> str:
        """Return the cursor as an encrypted token that is safe in a URL."""
        raw = f"{self.create_time.isoformat()}|{self.id}".encode()
        return _fernet.encrypt(raw).decode()

    @classmethod
    def decode(cls, token: str, *, ttl_s: int = PAGING_LIMITS.token_ttl_s) -> "Cursor":
        """Read a token made by ``encode``.

        Args:
            token: The token a caller sent.
            ttl_s: How many seconds old the token may be.

        Raises:
            RefusedError: The token was not made by this process, was altered,
                or is too old. Code ``INVALID_PAGE_TOKEN``.
        """
        try:
            raw = _fernet.decrypt(token, ttl=ttl_s).decode()
            create_time, _, row_id = raw.partition("|")
            return cls(create_time=datetime.fromisoformat(create_time), id=UUID(row_id))
        except (InvalidToken, ValueError, TypeError):
            raise RefusedError(
                "INVALID_PAGE_TOKEN",
                "The page token is not one this API returned, or it is more than "
                "an hour old. Start again from the first page.",
            ) from None
