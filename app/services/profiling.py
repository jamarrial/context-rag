"""Build a document's profile: facts read from the parse, then a model's part.

Code fills in everything the upload and the parse give. The model's answer
adds the rest, and each fact it names keeps only the places code finds.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from docling_core.types.doc.document import DoclingDocument
from pydantic import BaseModel, ConfigDict

from app.domain.limits import INGEST_LIMITS, IngestLimits
from app.domain.profile import (
    DocumentProfile,
    KeyField,
    ModelProfile,
    Section,
    TableSummary,
)
from app.llm.gateway import ModelAnswer, ModelCallError
from app.llm.profiler import profile_text
from app.retrieval.locating import locate_quote
from app.retrieval.parsing import item_position, page_count, title_of

HEADING_LABELS = frozenset({"title", "section_header"})

type ProfileCall = Callable[[str], Awaitable[ModelAnswer[ModelProfile]]]
"""Takes the text sent to the model and returns its part of the profile."""


class UploadFacts(BaseModel):
    """What is known about a file from the upload alone."""

    model_config = ConfigDict(frozen=True)

    media_type: str
    size_bytes: int
    content_hash: str


class ProfileResult(BaseModel):
    """A finished profile, the model's raw answer, and whether a person should look."""

    profile: DocumentProfile
    raw: dict[str, Any] | None
    needs_review: bool


def _label(item: object) -> str:
    label = getattr(item, "label", "")
    return str(getattr(label, "value", label))


def sections_of(document: DoclingDocument) -> list[Section]:
    """Read a document's headings, with the pages each section spans.

    A section runs to the page the next heading is on, or to the last page.
    Page numbers are absent for a file type without pages.
    """
    headings = [
        (item.text.strip(), item_position(item))
        for item in document.texts
        if _label(item) in HEADING_LABELS and item.text.strip()
    ]
    last_page = page_count(document) or None
    sections: list[Section] = []
    for index, (text, position) in enumerate(headings):
        following = headings[index + 1][1].page if index + 1 < len(headings) else None
        sections.append(
            Section(
                heading=text,
                ref=position.ref,
                page_start=position.page,
                page_end=(following or last_page) if position.page else None,
            )
        )
    return sections


def tables_of(document: DoclingDocument) -> list[TableSummary]:
    """Read a document's tables: the cells of each first row, and its row count."""
    tables: list[TableSummary] = []
    for table in document.tables:
        position = item_position(table)
        first_row = table.data.grid[0] if table.data.grid else []
        tables.append(
            TableSummary(
                ref=position.ref,
                columns=[cell.text for cell in first_row],
                rows=table.data.num_rows,
                page=position.page,
            )
        )
    return tables


def derive_profile(
    document: DoclingDocument, facts: UploadFacts, *, text_chars_sent: int
) -> DocumentProfile:
    """Build the part of a profile that needs no model.

    Args:
        document: The parsed document.
        facts: What the upload itself gives.
        text_chars_sent: How many characters of text go to the model.
    """
    title = title_of(document)
    return DocumentProfile(
        media_type=facts.media_type,
        size_bytes=facts.size_bytes,
        content_hash=facts.content_hash,
        page_count=page_count(document),
        title=title,
        title_source="parse" if title else "none",
        sections=sections_of(document),
        tables=tables_of(document),
        text_chars_total=len(document.export_to_markdown()),
        text_chars_sent=text_chars_sent,
    )


def add_model_part(
    profile: DocumentProfile,
    answer: ModelAnswer[ModelProfile],
    document: DoclingDocument,
) -> DocumentProfile:
    """Add a model's answer to a profile, keeping only what code can place.

    Each key field's words are looked up in the parse. Words found once give
    the field its place. Words found more than once keep every place and mark
    the field ambiguous. Words not found drop the field. The model's title is
    used only when the parse has none.
    """
    model_part = answer.output
    key_fields: list[KeyField] = []
    dropped = 0
    for claim in model_part.key_fields:
        places = locate_quote(document, claim.quote)
        if not places:
            dropped += 1
            continue
        key_fields.append(
            KeyField(
                name=claim.name,
                value=claim.value,
                value_type=claim.value_type,
                quote=claim.quote,
                places=places,
                ambiguous=len(places) > 1,
            )
        )
    update: dict[str, Any] = {
        "doc_kind": model_part.doc_kind,
        "language": model_part.language,
        "key_fields": key_fields,
        "key_fields_dropped": dropped,
        "sensitivity": model_part.sensitivity,
        "summary": model_part.summary,
        "unreadable": model_part.unreadable,
        "profiled_by": answer.model_name,
    }
    if profile.title is None and model_part.title:
        update["title"] = model_part.title
        update["title_source"] = "model"
    return profile.model_copy(update=update)


async def _default_call(text: str, limits: IngestLimits) -> ModelAnswer[ModelProfile]:
    return await profile_text(
        text,
        output_retries=limits.profile_retries,
        timeout_s=limits.profile_timeout_s,
    )


async def build_profile(
    document: DoclingDocument,
    facts: UploadFacts,
    *,
    call: ProfileCall | None = None,
    limits: IngestLimits = INGEST_LIMITS,
) -> ProfileResult:
    """Profile one parsed document.

    The model is sent the document's text up to the budget in ``limits``.
    When it gives no valid answer, the profile keeps its derived part and the
    result asks for review.

    Args:
        document: The parsed document.
        facts: What the upload itself gives.
        call: Asks the model. Defaults to the profiler behind the catalog alias.
        limits: The text budget, the retry count and the time allowed.

    Returns:
        The profile, the model's raw answer when there is one, and whether a
        person should look at the item.
    """
    text = document.export_to_markdown()[: limits.profile_max_chars]
    profile = derive_profile(document, facts, text_chars_sent=len(text))
    try:
        answer = await (call(text) if call else _default_call(text, limits))
    except ModelCallError as error:
        return ProfileResult(
            profile=profile.model_copy(update={"profile_error": error.code}),
            raw=None,
            needs_review=True,
        )
    return ProfileResult(
        profile=add_model_part(profile, answer, document),
        raw=answer.output.model_dump(mode="json"),
        needs_review=False,
    )
