"""The caller of a request, and the one organization and user that exist."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict

FIXED_ORG_ID = UUID("00000000-0000-4000-8000-000000000001")
FIXED_USER_ID = UUID("00000000-0000-4000-8000-000000000002")


class Principal(BaseModel):
    """One user acting inside one organization."""

    model_config = ConfigDict(frozen=True)

    user_id: UUID
    org_id: UUID


FIXED_PRINCIPAL = Principal(user_id=FIXED_USER_ID, org_id=FIXED_ORG_ID)
"""The caller of every request. The migration seeds its two rows."""
