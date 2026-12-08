"""An item: one uploaded file of an experience."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from app.domain.base import AS_STRING, ApiModel
from app.domain.states import ItemState, ItemType


class Item(ApiModel):
    """One uploaded file and how far its reading has come."""

    id: UUID
    """The id to read or delete this item by."""

    experience_id: UUID
    """The experience the item belongs to."""

    type: Annotated[ItemType, AS_STRING]
    """What the item is: `DOCUMENT` or `TABLE`. Every upload is a `DOCUMENT`. It never changes."""

    title: str
    """The name the file was uploaded under."""

    media_type: str
    """The media type of the file, decided by its extension."""

    size_bytes: int
    """The size of the file, in bytes."""

    content_hash: str
    """The SHA-256 hash of the file's bytes."""

    item_date: date | None
    """The date the information refers to, when the caller gave one."""

    state: Annotated[ItemState, AS_STRING]
    """`PENDING` while the file is read, `READY` once it can be searched, `FAILED` when it could not be read."""

    review_required: bool
    """True when the profiling model gave no valid answer. The item is still searchable."""

    create_time: datetime
    """When the item was first uploaded."""


class ItemPage(ApiModel):
    """One page of an experience's items, newest first."""

    results: list[Item]
    """The items on this page."""

    next_page_token: str | None = None
    """Send this as `pageToken` to get the next page. `null` on the last page."""
