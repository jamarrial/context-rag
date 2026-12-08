"""An experience: one instance that will be checked against a policy."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.domain.base import ApiModel, ApiRequest


class ExperienceCreate(ApiRequest):
    """What a caller gives to create an experience."""

    experience_type: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9_-]+$")
    """The sort of instance this is, such as `loan_application`. Lowercase letters, digits, `_` and `-`. It decides which rules apply."""


class Experience(ApiModel):
    """One instance, and whether it has been deleted."""

    id: UUID
    """The id every other route takes in its path to name this experience."""

    experience_type: str
    """The sort of instance this is. It decides which rules apply."""

    deleted: bool
    """True once the experience has been deleted. A deleted experience can be read and restored, and nothing else can be done with it."""

    create_time: datetime
    """When the experience was created."""

    delete_time: datetime | None
    """When the experience was deleted. `null` while `deleted` is false."""


class ExperiencePage(ApiModel):
    """One page of experiences, newest first."""

    results: list[Experience]
    """The experiences on this page."""

    next_page_token: str | None = None
    """Send this as `pageToken` to get the next page. `null` on the last page."""
