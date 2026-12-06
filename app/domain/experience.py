"""An experience: one instance that will be checked against a policy."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.domain.base import ApiModel
from app.domain.states import ExperienceStatus


class ExperienceCreate(ApiModel):
    """What a caller gives to create an experience."""

    experience_type: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9_-]+$")
    """The kind of instance, such as `loan_application`. Lowercase letters, digits, `_` and `-`. It decides which rules apply."""


class Experience(ApiModel):
    """One instance and where it is in its life."""

    id: UUID
    """The id every other route takes in its path to name this experience."""

    experience_type: str
    """The kind of instance. It decides which rules apply."""

    status: ExperienceStatus
    """Always `active` in a response. A deleted experience is not returned by any route."""

    created_at: datetime
    """When the experience was created."""


class ExperiencePage(ApiModel):
    """One page of experiences, newest first."""

    experiences: list[Experience]
    """The experiences on this page."""

    next_page_token: str | None = None
    """Pass this as `page_token` to get the next page. `null` on the last page."""
