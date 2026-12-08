import os
import subprocess
import sys
from pathlib import Path

import pytest
from huggingface_hub import scan_cache_dir

from app.retrieval.parsing import (
    MEDIA_TYPES,
    FileType,
    ParseError,
    dump_parse,
    file_type,
    item_position,
    load_parse,
    page_count,
    parse,
    title_of,
)
from ops._shared import DOCLING_LAYOUT_REPO, DOCLING_TABLE_REPO, ROOT
from tests.fixtures import samples

LIMITS = {"max_bytes": 1_000_000, "max_pages": 10}


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("stub.pdf", FileType.PDF),
        ("Letter.DOCX", FileType.DOCX),
        ("lease.md", FileType.MARKDOWN),
        ("lease.markdown", FileType.MARKDOWN),
        ("bill.txt", FileType.TEXT),
    ],
)
def test_the_extension_decides_the_file_type(name: str, kind: FileType) -> None:
    assert file_type(name) is kind
    assert kind in MEDIA_TYPES


@pytest.mark.parametrize("name", ["sheet.xlsx", "data.csv", "noextension", "a.pdf.exe"])
def test_any_other_extension_is_refused(name: str) -> None:
    with pytest.raises(ParseError) as raised:
        parse(b"x", name, **LIMITS)

    assert raised.value.code == "UNSUPPORTED_TYPE"


def test_a_file_over_the_size_limit_is_refused_before_it_is_read() -> None:
    with pytest.raises(ParseError) as raised:
        parse(b"x" * 11, "bill.txt", max_bytes=10, max_pages=10)

    assert raised.value.code == "TOO_LARGE"


def test_a_file_that_is_not_what_its_name_says_is_unreadable() -> None:
    with pytest.raises(ParseError) as raised:
        parse(b"%PDF-1.4 not really", "stub.pdf", **LIMITS)

    assert raised.value.code == "UNREADABLE"


def test_a_pdf_with_too_many_pages_is_refused() -> None:
    with pytest.raises(ParseError) as raised:
        parse(samples.pdf_bytes(), "stub.pdf", max_bytes=1_000_000, max_pages=1)

    assert raised.value.code == "TOO_MANY_PAGES"


def test_a_pdf_is_parsed_with_a_page_and_a_box_for_each_element() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)

    positions = [item_position(item) for item in document.texts]
    text = " ".join(item.text for item in document.texts)
    assert page_count(document) == 2
    assert "Net pay for the period was 3,310.42 dollars." in text
    assert {position.page for position in positions} == {1, 2}
    assert all(position.box is not None for position in positions)
    assert all(position.reference.startswith("#/texts/") for position in positions)


def test_a_docx_is_parsed_with_its_headings_and_its_table() -> None:
    document = parse(samples.docx_bytes(), "letter.docx", **LIMITS)

    labels = [item.label.value for item in document.texts]
    assert "section_header" in labels
    assert len(document.tables) == 1
    assert page_count(document) == 0
    assert item_position(document.texts[0]).page is None
    assert item_position(document.tables[0]).label == "table"


def test_markdown_is_parsed_with_its_title() -> None:
    document = parse(samples.MARKDOWN.encode(), "lease.md", **LIMITS)

    assert title_of(document) == "Lease Agreement"
    assert any("1,450 dollars" in item.text for item in document.texts)


def test_a_text_file_keeps_its_paragraphs_and_has_no_title() -> None:
    document = parse(samples.TEXT.encode(), "bill.txt", **LIMITS)

    texts = [item.text for item in document.texts]
    assert texts[0] == "Utility bill"
    assert any("86.40 dollars" in text for text in texts)
    assert title_of(document) is None


def test_a_stored_parse_loads_back_equal() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)

    assert load_parse(dump_parse(document)) == document


def test_the_models_reset_removes_are_the_ones_the_pdf_reader_loaded() -> None:
    parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)

    cached = {repo.repo_id for repo in scan_cache_dir().repos}
    assert {DOCLING_LAYOUT_REPO, DOCLING_TABLE_REPO} <= cached


def test_a_pdf_without_downloaded_models_fails_as_models_missing(
    tmp_path: Path,
) -> None:
    script = (
        "from app.retrieval.parsing import ParseError, parse\n"
        "from tests.fixtures import samples\n"
        "try:\n"
        "    parse(samples.pdf_bytes(), 'a.pdf', max_bytes=10**6, max_pages=10)\n"
        "except ParseError as error:\n"
        "    print(error.code, '|', error.detail)\n"
    )
    env = {
        **os.environ,
        "HF_HOME": str(tmp_path),
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_CACHE": str(tmp_path / "hub"),
    }

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    assert "MODELS_MISSING | " in result.stdout, result.stderr[-2000:]
    assert "not available on the server" in result.stdout
