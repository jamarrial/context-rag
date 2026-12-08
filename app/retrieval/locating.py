"""Find a quote in a stored parse and say where it is.

This is the locating half of quote-then-locate: a model supplies words, and
code supplies every position.
"""

import unicodedata
from collections.abc import Callable
from typing import Literal

from docling_core.types.doc.document import DoclingDocument

from app.domain.locator import QuotePlace
from app.retrieval.parsing import item_position

type _Span = tuple[int, int]


def _normalize(text: str) -> tuple[str, list[int]]:
    """Fold case, drop punctuation and collapse spacing.

    Returns:
        The folded text, and for each of its characters the index in ``text``
        it came from.
    """
    folded: list[str] = []
    sources: list[int] = []
    pending_space = False
    for index, char in enumerate(text):
        if char.isspace():
            pending_space = bool(folded)
            continue
        if unicodedata.category(char).startswith("P"):
            continue
        if pending_space:
            folded.append(" ")
            sources.append(index)
            pending_space = False
        for lowered in char.casefold():
            folded.append(lowered)
            sources.append(index)
    return "".join(folded), sources


def _exact_spans(text: str, quote: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = text.find(quote)
    while start != -1:
        spans.append((start, start + len(quote)))
        start = text.find(quote, start + len(quote))
    return spans


def _normalized_spans(text: str, quote: str) -> list[tuple[int, int]]:
    folded_quote, _ = _normalize(quote)
    if not folded_quote:
        return []
    folded_text, sources = _normalize(text)
    return [
        (sources[start], sources[end - 1] + 1)
        for start, end in _exact_spans(folded_text, folded_quote)
    ]


def contains(text: str, part: str) -> bool:
    """Say whether ``part`` occurs in ``text``, ignoring case, punctuation and spacing.

    An empty ``part``, or one that is only punctuation, occurs nowhere.
    """
    folded_part, _ = _normalize(part)
    return bool(folded_part) and folded_part in _normalize(text)[0]


def locate_quote(document: DoclingDocument, quote: str) -> list[QuotePlace]:
    """Return every place a quote occurs in a parsed document.

    The quote is looked for inside each paragraph, heading and table cell. It
    is tried character for character first. Only when that finds nothing is
    it tried again with letter case, punctuation and spacing ignored. A quote
    that runs across two elements is not found.

    Args:
        document: A document from ``parse`` or ``load_parse``.
        quote: The words to find.

    Returns:
        The places in reading order: text elements first, then tables. Empty
        when the quote is not in the document. More than one entry means the
        words occur more than once, and the caller must not pick one.
    """
    quote = quote.strip()
    if not quote:
        return []
    passes: tuple[
        tuple[Literal["EXACT", "NORMALIZED"], Callable[[str, str], list[_Span]]], ...
    ] = (("EXACT", _exact_spans), ("NORMALIZED", _normalized_spans))
    for matched_by, spans_of in passes:
        places: list[QuotePlace] = []
        for item in document.texts:
            position = item_position(item)
            for start, end in spans_of(item.text, quote):
                places.append(
                    QuotePlace(
                        item=position,
                        character_start=start,
                        character_end=end,
                        matched_by=matched_by,
                    )
                )
        for table in document.tables:
            position = item_position(table)
            for cell in table.data.table_cells:
                for start, end in spans_of(cell.text, quote):
                    places.append(
                        QuotePlace(
                            item=position,
                            character_start=start,
                            character_end=end,
                            row=cell.start_row_offset_idx,
                            column=cell.start_col_offset_idx,
                            matched_by=matched_by,
                        )
                    )
        if places:
            return places
    return []
