from functools import cache

from docling_core.types.doc.document import DoclingDocument

from app.retrieval.locating import locate_quote
from app.retrieval.parsing import parse
from tests.fixtures import samples

LIMITS = {"max_bytes": 1_000_000, "max_pages": 10}


@cache
def pdf() -> DoclingDocument:
    return parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)


@cache
def docx() -> DoclingDocument:
    return parse(samples.docx_bytes(), "letter.docx", **LIMITS)


def text_at(document: DoclingDocument, ref: str) -> str:
    return next(item.text for item in document.texts if item.self_ref == ref)


def test_words_that_occur_once_give_one_place_with_the_parse_position() -> None:
    quote = "Net pay for the period was 3,310.42 dollars."

    places = locate_quote(pdf(), quote)

    assert len(places) == 1
    place = places[0]
    assert place.matched_by == "EXACT"
    assert place.item.page == 1
    assert place.item.box is not None
    assert (
        text_at(pdf(), place.item.reference)[
            place.character_start : place.character_end
        ]
        == quote
    )


def test_words_that_occur_twice_give_both_places_in_reading_order() -> None:
    places = locate_quote(pdf(), "Pay date: 3 October 2026")

    assert [place.item.page for place in places] == [1, 2]
    assert {place.matched_by for place in places} == {"EXACT"}


def test_words_that_do_not_occur_give_no_place() -> None:
    assert locate_quote(pdf(), "Net pay for the period was 9,999.99 dollars.") == []
    assert locate_quote(pdf(), "   ") == []
    assert locate_quote(pdf(), "...") == []


def test_a_quote_that_differs_in_case_and_punctuation_matches_normalized() -> None:
    places = locate_quote(pdf(), "net pay for the period was  3,310.42 DOLLARS")

    assert len(places) == 1
    place = places[0]
    assert place.matched_by == "NORMALIZED"
    found = text_at(pdf(), place.item.reference)[
        place.character_start : place.character_end
    ]
    assert found == "Net pay for the period was 3,310.42 dollars"


def test_an_exact_match_is_never_mixed_with_a_normalized_one() -> None:
    places = locate_quote(docx(), "Compensation")

    assert [place.matched_by for place in places] == ["EXACT"]


def test_a_quote_in_a_table_cell_gives_its_row_and_column() -> None:
    places = locate_quote(docx(), "51,000")

    labels = [place.item.label for place in places]
    cell = next(place for place in places if place.item.label == "table")
    assert labels == ["text", "table"]
    assert (cell.row, cell.column) == (1, 1)
    assert cell.item.page is None


def test_a_file_without_pages_still_gives_the_element_and_the_span() -> None:
    document = parse(samples.TEXT.encode(), "bill.txt", **LIMITS)

    places = locate_quote(document, "86.40 dollars")

    assert len(places) == 1
    assert places[0].item.page is None
    assert places[0].item.box is None
    assert places[0].item.reference.startswith("#/texts/")
    assert places[0].character_end - places[0].character_start == len("86.40 dollars")


def test_a_quote_that_runs_across_two_elements_is_not_found() -> None:
    assert locate_quote(pdf(), "Pay Statement Employer: Northwind Traders") == []
