from app.llm.catalog import load_catalog
from app.retrieval.chunking import chunk_document, chunker_settings, count_tokens
from app.retrieval.parsing import parse
from tests.fixtures import samples

EMBEDDER = load_catalog().retrieval.embedder
LIMITS = {"max_bytes": 1_000_000, "max_pages": 10}
SMALL = {"tokenizer_model": EMBEDDER, "max_tokens": 32}


def test_each_chunk_has_two_texts_a_hash_and_a_place() -> None:
    document = parse(samples.MARKDOWN.encode(), "lease.md", **LIMITS)

    chunks = chunk_document(document, **SMALL)

    rent = next(chunk for chunk in chunks if "1,450 dollars" in chunk.text)
    assert [chunk.position for chunk in chunks] == list(range(len(chunks)))
    assert rent.text.startswith("The monthly rent")
    assert rent.embedded_text.startswith("Lease Agreement\nRent\n")
    assert rent.locator.headings == ["Lease Agreement", "Rent"]
    assert [item.reference for item in rent.locator.items] == ["#/texts/3"]
    assert rent.locator.pages == []
    assert len(rent.content_hash) == 64
    assert len({chunk.content_hash for chunk in chunks}) == len(chunks)


def test_no_chunk_exceeds_the_token_limit() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)

    chunks = chunk_document(document, **SMALL)

    assert len(chunks) > 2
    assert all(count_tokens(chunk.embedded_text, **SMALL) <= 32 for chunk in chunks)


def test_a_pdf_chunk_knows_its_pages_and_boxes() -> None:
    document = parse(samples.pdf_bytes(), "pay-stub.pdf", **LIMITS)

    chunks = chunk_document(document, tokenizer_model=EMBEDDER, max_tokens=512)

    year = next(chunk for chunk in chunks if "38,250.00" in chunk.text)
    assert year.locator.pages == [2]
    assert year.locator.headings == ["Year to Date"]
    assert all(item.box is not None for item in year.locator.items)


def test_a_table_in_a_document_becomes_searchable_text() -> None:
    document = parse(samples.docx_bytes(), "letter.docx", **LIMITS)

    chunks = chunk_document(document, tokenizer_model=EMBEDDER, max_tokens=512)

    table = next(
        chunk
        for chunk in chunks
        if any(item.label == "table" for item in chunk.locator.items)
    )
    assert "Bonus" in table.text
    assert "2,000" in table.text


def test_the_settings_name_what_decides_a_split() -> None:
    settings = chunker_settings(EMBEDDER, 512)

    assert settings["tokenizer"] == EMBEDDER
    assert settings["max_tokens"] == 512
    assert settings["docling_core"]
