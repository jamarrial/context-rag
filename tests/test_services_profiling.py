from typing import Any

import pytest

from app.domain.limits import IngestLimits
from app.domain.profile import ModelProfile
from app.llm.gateway import ModelAnswer, ModelCallError
from app.retrieval.parsing import parse
from app.services.profiling import UploadFacts, build_profile, derive_profile
from tests.fixtures import samples

pytestmark = pytest.mark.anyio

LIMITS = {"max_bytes": 1_000_000, "max_pages": 10}
FACTS = UploadFacts(
    media_type="application/pdf", size_bytes=1285, content_hash="a" * 64
)


def model_part(**changes: Any) -> ModelProfile:
    return ModelProfile.model_validate(
        {
            "document_kind": "STATEMENT",
            "language": "en",
            "summary": "A pay statement. It states gross and net pay.",
            **changes,
        }
    )


def answering(part: ModelProfile, seen: list[str] | None = None):  # type: ignore[no-untyped-def]
    async def call(text: str) -> ModelAnswer[ModelProfile]:
        if seen is not None:
            seen.append(text)
        return ModelAnswer(output=part, model_name="test:model")

    return call


def claim(name: str, quote: str, value: str | None = None) -> dict[str, str]:
    return {
        "name": name,
        "value": value if value is not None else quote.split()[-1],
        "value_type": "TEXT",
        "quote": quote,
    }


def test_a_pdf_gives_pages_sections_and_file_facts_without_a_model() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)

    profile = derive_profile(
        document, FACTS, text_character_count=250, sent_character_count=10
    )

    assert profile.layer == "INSTANCE"
    assert profile.page_count == 2
    assert (profile.media_type, profile.size_bytes) == ("application/pdf", 1285)
    assert [
        (section.heading, section.page_start, section.page_end)
        for section in profile.sections
    ] == [("Pay Statement", 1, 2), ("Year to Date", 2, 2)]
    assert (profile.text_character_count, profile.sent_character_count) == (250, 10)
    assert profile.document_kind is None
    assert profile.profiled_by is None


def test_a_docx_gives_its_table_columns_and_no_pages() -> None:
    document = parse(samples.docx_bytes(), "letter.docx", **LIMITS)

    profile = derive_profile(
        document, FACTS, text_character_count=0, sent_character_count=0
    )

    assert profile.page_count == 0
    assert [(table.columns, table.rows, table.page) for table in profile.tables] == [
        (["Item", "Amount"], 3, None)
    ]
    assert {section.page_start for section in profile.sections} == {None}


async def test_a_title_in_the_parse_wins_over_a_models_title() -> None:
    document = parse(samples.MARKDOWN.encode(), "lease.md", **LIMITS)

    result = await build_profile(
        document, FACTS, call=answering(model_part(title="Rental contract"))
    )

    assert result.profile.title == "Lease Agreement"
    assert result.profile.title_source == "PARSE"


async def test_a_models_title_is_used_only_when_the_parse_has_none() -> None:
    document = parse(samples.TEXT.encode(), "bill.txt", **LIMITS)

    with_title = await build_profile(
        document, FACTS, call=answering(model_part(title="Utility bill"))
    )
    without = await build_profile(document, FACTS, call=answering(model_part()))

    assert (with_title.profile.title, with_title.profile.title_source) == (
        "Utility bill",
        "MODEL",
    )
    assert (without.profile.title, without.profile.title_source) == (None, "NONE")


async def test_key_fields_keep_only_the_places_code_finds() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)
    part = model_part(
        key_fields=[
            claim("net pay", "Net pay for the period was 3,310.42 dollars."),
            claim("pay date", "Pay date: 3 October 2026"),
            claim("bonus", "A bonus of 500 dollars was paid."),
        ]
    )

    result = await build_profile(document, FACTS, call=answering(part))

    once, twice = result.profile.key_fields
    assert result.review_required is False
    assert result.profile.key_fields_dropped == 1
    assert (once.name, once.ambiguous, len(once.places)) == ("net pay", False, 1)
    assert once.places[0].item.page == 1
    assert (twice.name, twice.ambiguous) == ("pay date", True)
    assert [place.item.page for place in twice.places] == [1, 2]
    assert result.profile.profiled_by == "test:model"
    assert result.raw is not None
    assert len(result.raw["key_fields"]) == 3


async def test_a_failed_model_call_leaves_the_derived_part_and_asks_for_review() -> (
    None
):
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)

    async def call(text: str) -> ModelAnswer[ModelProfile]:
        raise ModelCallError("INVALID_OUTPUT", "no valid answer")

    result = await build_profile(document, FACTS, call=call)

    assert result.review_required is True
    assert result.raw is None
    assert result.profile.profile_error == "INVALID_OUTPUT"
    assert result.profile.page_count == 2
    assert result.profile.sections
    assert result.profile.document_kind is None
    assert result.profile.key_fields == []


async def test_the_model_is_sent_no_more_than_the_text_budget() -> None:
    document = parse(samples.MARKDOWN.encode(), "lease.md", **LIMITS)
    seen: list[str] = []

    result = await build_profile(
        document,
        FACTS,
        call=answering(model_part(), seen),
        limits=IngestLimits(profile_max_chars=40),
    )

    assert len(seen[0]) == 40
    assert result.profile.sent_character_count == 40
    assert result.profile.text_character_count > 40


async def test_a_value_that_is_not_in_its_quote_drops_the_field() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)
    quote = "Net pay for the period was 3,310.42 dollars."
    part = model_part(
        key_fields=[
            claim("net pay", quote, value="3,310.42"),
            claim("net pay, loosely", quote, value="3310.42 DOLLARS"),
            claim("net pay, invented", quote, value="9,999.99"),
            claim("net pay, reformatted", quote, value="USD 3,310.42"),
        ]
    )

    result = await build_profile(document, FACTS, call=answering(part))

    assert [field.name for field in result.profile.key_fields] == [
        "net pay",
        "net pay, loosely",
    ]
    assert result.profile.key_fields_dropped == 2


async def test_words_found_at_too_many_places_drop_the_field() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)
    part = model_part(key_fields=[claim("pay date", "Pay date: 3 October 2026")])

    kept = await build_profile(document, FACTS, call=answering(part))
    dropped = await build_profile(
        document,
        FACTS,
        call=answering(part),
        limits=IngestLimits(max_quote_places=1),
    )

    assert len(kept.profile.key_fields[0].places) == 2
    assert dropped.profile.key_fields == []
    assert dropped.profile.key_fields_dropped == 1


def test_a_quote_shorter_than_four_characters_is_not_a_valid_answer() -> None:
    with pytest.raises(ValueError, match="quote"):
        model_part(key_fields=[claim("amount", "$5", value="5")])
