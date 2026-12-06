"""An item: one uploaded file of an experience."""

from datetime import date, datetime
from uuid import UUID

from app.domain.base import ApiModel
from app.domain.operation import Operation
from app.domain.profile import DocumentProfile
from app.domain.states import ItemKind, ItemStatus


class Item(ApiModel):
    """One uploaded file and how far its ingest has come."""

    id: UUID
    """The id to read or delete this item by."""

    experience_id: UUID
    """The experience the item belongs to."""

    kind: ItemKind
    """What the item is. Every upload is a `document`."""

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

    status: ItemStatus
    """`pending` while it is read, `ready` once it can be searched, `failed` when it could not be read."""

    needs_review: bool
    """True when the profiling model gave no valid answer. The item is still searchable."""

    created_at: datetime
    """When the item was uploaded."""


class ItemDetail(Item):
    """An item with what is known about its document."""

    profile: DocumentProfile | None
    """The document's profile. `null` until the item is `ready`."""


class ItemPage(ApiModel):
    """One page of an experience's items, newest first."""

    items: list[Item]
    """The items on this page."""

    next_page_token: str | None = None
    """Pass this as `page_token` to get the next page. `null` on the last page."""


class Upload(ApiModel):
    """The answer to an upload: the item and the operation that reads it."""

    item: Item
    """The item the file became, or the item that already held the same bytes."""

    operation: Operation
    """The operation that reads the file. Follow it to know when the item can be searched."""
