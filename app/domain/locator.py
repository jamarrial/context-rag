"""Where a piece of text sits in a parsed document.

Every value here is read from the stored parse by code. No model supplies one.
"""

from typing import Annotated, Literal

from pydantic import Field

from app.domain.base import AS_STRING, ApiModel


class Box(ApiModel):
    """A rectangle on a page, in the page's own units."""

    left: float
    """Distance of the left edge from the left of the page."""

    top: float
    """Vertical position of the top edge."""

    right: float
    """Distance of the right edge from the left of the page."""

    bottom: float
    """Vertical position of the bottom edge."""

    origin: Annotated[Literal["BOTTOM_LEFT", "TOP_LEFT"], AS_STRING]
    """The corner of the page that vertical positions are measured from: `BOTTOM_LEFT` or `TOP_LEFT`."""


class ItemPosition(ApiModel):
    """One element of a parsed document: a paragraph, a heading or a table."""

    reference: str
    """The element's address inside the stored parse, such as `#/texts/3`."""

    label: str
    """What the parser took the element for, in the parser's own words and spelling, such as `text`, `section_header` or `table`. The set is the parser's and grows with it."""

    page: int | None = Field(default=None, ge=1)
    """The page the element is on, counted from 1. `null` for a file type without pages."""

    box: Box | None = None
    """The element's rectangle on its page. `null` for a file type without pages."""


class ChunkLocator(ApiModel):
    """Where a chunk came from in its document."""

    headings: list[str]
    """The section headings above the chunk, outermost first."""

    items: list[ItemPosition]
    """The elements the chunk's text was taken from, in reading order."""

    pages: list[int]
    """The pages those elements are on, in ascending order. Empty without pages."""


class QuotePlace(ApiModel):
    """One place where a quote occurs in a parsed document."""

    item: ItemPosition
    """The element that holds the quote."""

    character_start: int = Field(ge=0)
    """Where the quote starts in the element's text, counted from 0."""

    character_end: int = Field(ge=0)
    """Where the quote ends in the element's text. The character at this index is not part of it."""

    row: int | None = Field(default=None, ge=0)
    """For a quote in a table: the row of its cell, counted from 0."""

    column: int | None = Field(default=None, ge=0)
    """For a quote in a table: the column of its cell, counted from 0."""

    matched_by: Annotated[Literal["EXACT", "NORMALIZED"], AS_STRING]
    """`EXACT` when the quote matched character for character. `NORMALIZED` when it matched once spacing, punctuation and letter case were ignored."""
