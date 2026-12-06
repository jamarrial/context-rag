"""Opaque page tokens for lists that are read newest first."""

import base64
import binascii
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.domain.errors import RefusedError


class Cursor(BaseModel):
    """The last row of a page: where the next page starts after."""

    model_config = ConfigDict(frozen=True)

    created_at: datetime
    id: UUID

    def encode(self) -> str:
        """Return the cursor as a token that is safe in a URL."""
        raw = f"{self.created_at.isoformat()}|{self.id}".encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    @classmethod
    def decode(cls, token: str) -> "Cursor":
        """Read a token made by ``encode``.

        Raises:
            RefusedError: The token was not made by this application. Code
                ``invalid_page_token``.
        """
        try:
            padded = token + "=" * (-len(token) % 4)
            created_at, _, row_id = (
                base64.urlsafe_b64decode(padded).decode().partition("|")
            )
            return cls(created_at=datetime.fromisoformat(created_at), id=UUID(row_id))
        except (ValueError, binascii.Error, UnicodeDecodeError):
            raise RefusedError(
                "invalid_page_token",
                "The page token is not one this API returned.",
            ) from None
