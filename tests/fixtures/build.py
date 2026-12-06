"""Write ``sample.pdf`` and ``sample.docx`` from the lines in ``samples.py``.

Run as ``uv run python -m tests.fixtures.build`` after changing those lines,
and commit the two files.
"""

from docx import Document

from tests.fixtures.samples import (
    DOCX_FILE,
    DOCX_HEADING,
    DOCX_PARAGRAPHS,
    DOCX_SECOND_HEADING,
    DOCX_SECOND_PARAGRAPHS,
    DOCX_TABLE,
    PDF_FILE,
    PDF_PAGES,
)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf_bytes(pages: list[list[tuple[int, str]]]) -> bytes:
    """Build a text PDF by hand: one page per list of (font size, line)."""
    kids = " ".join(f"{4 + 2 * index} 0 R" for index in range(len(pages)))
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index, lines in enumerate(pages):
        height = 740
        parts = ["BT"]
        for size, text in lines:
            parts.append(f"/F1 {size} Tf 1 0 0 1 72 {height} Tm ({_escape(text)}) Tj")
            height -= size + 10
        parts.append("ET")
        stream = "\n".join(parts).encode("latin-1")
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                "/Resources << /Font << /F1 3 0 R >> >> "
                f"/Contents {5 + 2 * index} 0 R >>"
            ).encode()
        )
        objects.append(
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
        )
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def write_docx() -> None:
    document = Document()
    document.add_heading(DOCX_HEADING, level=1)
    for paragraph in DOCX_PARAGRAPHS:
        document.add_paragraph(paragraph)
    document.add_heading(DOCX_SECOND_HEADING, level=2)
    for paragraph in DOCX_SECOND_PARAGRAPHS:
        document.add_paragraph(paragraph)
    table = document.add_table(rows=len(DOCX_TABLE), cols=2)
    for row, (left, right) in enumerate(DOCX_TABLE):
        table.cell(row, 0).text = left
        table.cell(row, 1).text = right
    document.save(str(DOCX_FILE))


if __name__ == "__main__":
    PDF_FILE.write_bytes(pdf_bytes(PDF_PAGES))
    write_docx()
    print(f"wrote {PDF_FILE.name} and {DOCX_FILE.name}")
