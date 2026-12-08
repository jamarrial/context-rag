"""What is known about one document: read from its parse, and judged by a model.

``DocumentProfile`` is stored on the item. ``ModelProfile`` is the only part a
model fills in. It holds nothing the parse, the upload or the route already
gives: no layer, no sections, no tables, no page and no position.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.base import AS_STRING, ApiModel
from app.domain.locator import QuotePlace

PROFILE_SCHEMA_VERSION = 2


class DocumentKind(StrEnum):
    """What kind of document an item is."""

    FORM = "FORM"
    STATEMENT = "STATEMENT"
    LETTER = "LETTER"
    CONTRACT = "CONTRACT"
    CERTIFICATE = "CERTIFICATE"
    REPORT = "REPORT"
    OTHER = "OTHER"


class ValueType(StrEnum):
    """What kind of value a key field holds."""

    TEXT = "TEXT"
    DATE = "DATE"
    AMOUNT = "AMOUNT"
    NUMBER = "NUMBER"
    IDENTIFIER = "IDENTIFIER"


class Sensitivity(StrEnum):
    """A kind of sensitive content a document holds."""

    PERSONAL_DATA = "PERSONAL_DATA"
    FINANCIAL = "FINANCIAL"
    HEALTH = "HEALTH"
    GOVERNMENT_ID = "GOVERNMENT_ID"


class KeyFieldClaim(BaseModel):
    """One fact a model says a document states, with the words it read."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    name: str = Field(min_length=1, max_length=100)
    """A short name for the fact, such as `pay date` or `net pay`."""

    value: str = Field(min_length=1, max_length=500)
    """The value, copied exactly as it appears inside `quote`."""

    value_type: ValueType
    """What kind of value it is."""

    quote: str = Field(min_length=4, max_length=1000)
    """The exact words copied from the document that state the value. The value is part of them."""


class ModelProfile(BaseModel):
    """The part of a profile a model returns."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    document_kind: DocumentKind
    """What kind of document this is."""

    language: str = Field(min_length=2, max_length=35)
    """The main language of the document, as a language tag such as `en`."""

    title: str | None = Field(default=None, max_length=300)
    """A title for the document. Leave empty when it has no clear title."""

    key_fields: list[KeyFieldClaim] = Field(default_factory=list, max_length=40)
    """The dates, amounts, names and identifiers a reviewer would check."""

    sensitivity: list[Sensitivity] = Field(default_factory=list)
    """The kinds of sensitive content the document holds."""

    summary: str = Field(min_length=1, max_length=600)
    """Two sentences on what the document is and what it states."""

    unreadable: list[str] = Field(default_factory=list, max_length=20)
    """Notes on anything that could not be read. Empty when all was readable."""


class Section(ApiModel):
    """One heading of a document, read from its parse."""

    heading: str
    """The heading's text."""

    reference: str
    """The heading's address inside the stored parse."""

    page_start: int | None = None
    """The page the section starts on. `null` for a file type without pages."""

    page_end: int | None = None
    """The page the section ends on. `null` for a file type without pages."""


class TableSummary(ApiModel):
    """One table of a document, read from its parse."""

    reference: str
    """The table's address inside the stored parse."""

    columns: list[str]
    """The text of the cells in the table's first row."""

    rows: int
    """How many rows the table has, the first row included."""

    page: int | None = None
    """The page the table is on. `null` for a file type without pages."""


class KeyField(ApiModel):
    """One fact a document states, with the place code found it at."""

    name: str
    """A short name for the fact."""

    value: str
    """The value as the document writes it."""

    value_type: Annotated[ValueType, AS_STRING]
    """What the value is: `TEXT`, `DATE`, `AMOUNT`, `NUMBER` or `IDENTIFIER`."""

    quote: str
    """The words a model read the value from."""

    places: list[QuotePlace]
    """Every place those words occur in the stored parse, found by code."""

    ambiguous: bool
    """True when the words occur at more than one place. No place is preferred."""


class DocumentProfile(ApiModel):
    """What is known about one uploaded document."""

    schema_version: int = PROFILE_SCHEMA_VERSION
    """The version of this profile's shape."""

    layer: Annotated[Literal["INSTANCE"], AS_STRING] = "INSTANCE"
    """Which layer the document belongs to. Always `INSTANCE`: it is set from the route the file was uploaded through."""

    media_type: str
    """The media type of the uploaded file."""

    size_bytes: int
    """The size of the uploaded file."""

    content_hash: str
    """The SHA-256 hash of the uploaded file."""

    page_count: int
    """How many pages the parse found. 0 for a file type without pages."""

    title: str | None
    """The document's title."""

    title_source: Annotated[Literal["PARSE", "MODEL", "NONE"], AS_STRING]
    """Where the title came from: `PARSE` for the file's own title element, `MODEL` for a model's suggestion, `NONE` when there is no title."""

    sections: list[Section]
    """The document's headings in reading order, read from the parse."""

    tables: list[TableSummary]
    """The document's tables, read from the parse."""

    text_character_count: int
    """How many characters of text the document has."""

    sent_character_count: int
    """How many of those characters were sent to the profiling model."""

    document_kind: Annotated[DocumentKind, AS_STRING] | None = None
    """What a model took the document for: `FORM`, `STATEMENT`, `LETTER`, `CONTRACT`, `CERTIFICATE`, `REPORT` or `OTHER`. `null` when profiling failed."""

    language: str | None = None
    """The main language a model found. `null` when profiling failed."""

    key_fields: list[KeyField] = Field(default_factory=list)
    """The facts a model named whose words code found in the parse, with the value inside those words."""

    key_fields_dropped: int = 0
    """How many facts a model named that code could not confirm: the words are not in the parse, the value is not in the words, or the words occur at too many places to identify one."""

    sensitivity: list[Annotated[Sensitivity, AS_STRING]] = Field(default_factory=list)
    """The sensitive content a model found: any of `PERSONAL_DATA`, `FINANCIAL`, `HEALTH` and `GOVERNMENT_ID`."""

    summary: str | None = None
    """A model's two-sentence summary. `null` when profiling failed."""

    unreadable: list[str] = Field(default_factory=list)
    """A model's notes on anything it could not read."""

    profiled_by: str | None = None
    """The model that answered. `null` when profiling failed."""

    profile_error: (
        Annotated[Literal["INVALID_OUTPUT", "PROVIDER_ERROR"], AS_STRING] | None
    ) = None
    """Why profiling failed: `INVALID_OUTPUT` when the model gave no valid answer, `PROVIDER_ERROR` when no provider could be reached. `null` when it worked."""
