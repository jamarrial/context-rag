"""Build a document's profile: facts read from the parse, then a model's part.

Code fills in everything the upload and the parse give. The model's answer
adds the rest, and each fact it names keeps only the places code finds.
"""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

from anyio import to_thread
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
from app.retrieval.locating import contains, locate_quote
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
    review_required: bool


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
                reference=position.reference,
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
                reference=position.reference,
                columns=[cell.text for cell in first_row],
                rows=table.data.num_rows,
                page=position.page,
            )
        )
    return tables


def derive_profile(
    document: DoclingDocument,
    facts: UploadFacts,
    *,
    text_character_count: int,
    sent_character_count: int,
) -> DocumentProfile:
    """Build the part of a profile that needs no model.

    Args:
        document: The parsed document.
        facts: What the upload itself gives.
        text_character_count: How many characters of text the document has.
        sent_character_count: How many of them go to the model.
    """
    title = title_of(document)
    return DocumentProfile(
        media_type=facts.media_type,
        size_bytes=facts.size_bytes,
        content_hash=facts.content_hash,
        page_count=page_count(document),
        title=title,
        title_source="PARSE" if title else "NONE",
        sections=sections_of(document),
        tables=tables_of(document),
        text_character_count=text_character_count,
        sent_character_count=sent_character_count,
    )


def add_model_part(
    profile: DocumentProfile,
    answer: ModelAnswer[ModelProfile],
    document: DoclingDocument,
    *,
    max_places: int = INGEST_LIMITS.max_quote_places,
) -> DocumentProfile:
    """Add a model's answer to a profile, keeping only what code can confirm.

    Each key field's words are looked up in the parse. Words found once give
    the field its place. Words found more than once keep every place and mark
    the field ambiguous. A field is dropped when its words are not found, when
    its value is not part of its words, or when its words occur at more than
    ``max_places`` places. The model's title is used only when the parse has
    none.
    """
    model_part = answer.output
    key_fields: list[KeyField] = []
    dropped = 0
    for claim in model_part.key_fields:
        # The value is stored as what the document states, so it must be in
        # the words code found in the document.
        if not contains(claim.quote, claim.value):
            dropped += 1
            continue
        places = locate_quote(document, claim.quote)
        if not places or len(places) > max_places:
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
        "document_kind": model_part.document_kind,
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
        update["title_source"] = "MODEL"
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
    # Reading the parse is work for a thread: it can take a while on a long file.
    full_text = await to_thread.run_sync(document.export_to_markdown)
    text = full_text[: limits.profile_max_chars]
    profile = await to_thread.run_sync(
        partial(
            derive_profile,
            document,
            facts,
            text_character_count=len(full_text),
            sent_character_count=len(text),
        )
    )
    try:
        answer = await (call(text) if call else _default_call(text, limits))
    except ModelCallError as error:
        return ProfileResult(
            profile=profile.model_copy(update={"profile_error": error.code}),
            raw=None,
            review_required=True,
        )
    completed = await to_thread.run_sync(
        partial(
            add_model_part,
            profile,
            answer,
            document,
            max_places=limits.max_quote_places,
        )
    )
    return ProfileResult(
        profile=completed,
        raw=answer.output.model_dump(mode="json", by_alias=False),
        review_required=False,
    )
