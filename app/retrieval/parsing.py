"""Turn an uploaded file into a structured document with Docling."""

import io
from enum import StrEnum
from functools import lru_cache
from pathlib import PurePath
from threading import Lock

from docling.datamodel.base_models import DocumentStream, InputFormat
from docling.document_converter import DocumentConverter
from docling.exceptions import ConversionError
from docling_core.types.doc.document import DoclingDocument
from huggingface_hub.errors import LocalEntryNotFoundError

from app.domain.locator import Box, ItemPosition


class FileType(StrEnum):
    """The kinds of file an item may be."""

    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    TEXT = "text"


SUFFIXES = {
    ".pdf": FileType.PDF,
    ".docx": FileType.DOCX,
    ".md": FileType.MARKDOWN,
    ".markdown": FileType.MARKDOWN,
    ".txt": FileType.TEXT,
}
MEDIA_TYPES = {
    FileType.PDF: "application/pdf",
    FileType.DOCX: (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
    FileType.MARKDOWN: "text/markdown",
    FileType.TEXT: "text/plain",
}
# The name Docling is given decides which of its readers runs.
_DOCLING_SUFFIX = {
    FileType.PDF: ".pdf",
    FileType.DOCX: ".docx",
    FileType.MARKDOWN: ".md",
    # Docling has no plain-text reader. Its Markdown reader keeps paragraphs.
    FileType.TEXT: ".md",
}
_convert_lock = Lock()


class ParseError(Exception):
    """A file cannot be parsed. ``code`` says why, in a form a caller can branch on."""

    def __init__(self, code: str, detail: str) -> None:
        """Record why the parse failed.

        Args:
            code: One of ``UNSUPPORTED_TYPE``, ``TOO_LARGE``, ``TOO_MANY_PAGES``,
                ``UNREADABLE`` or ``MODELS_MISSING``.
            detail: One sentence a person can act on.
        """
        super().__init__(detail)
        self.code = code
        self.detail = detail


def file_type(filename: str) -> FileType:
    """Return the kind of file a name stands for, by its extension.

    Raises:
        ParseError: The extension is not one of ``.pdf``, ``.docx``, ``.md``,
            ``.markdown`` and ``.txt``. Code ``UNSUPPORTED_TYPE``.
    """
    suffix = PurePath(filename).suffix.lower()
    if suffix not in SUFFIXES:
        raise ParseError(
            "UNSUPPORTED_TYPE",
            "The file is not a PDF, DOCX, Markdown or text file. "
            f"Its name ends in `{suffix or 'no extension'}`.",
        )
    return SUFFIXES[suffix]


@lru_cache
def _converter() -> DocumentConverter:
    return DocumentConverter(
        allowed_formats=[InputFormat.PDF, InputFormat.DOCX, InputFormat.MD]
    )


def parse(
    data: bytes, filename: str, *, max_bytes: int, max_pages: int
) -> DoclingDocument:
    """Parse one uploaded file into a Docling document.

    A text file is read as Markdown: blank lines separate paragraphs, and a
    line that starts with ``#`` becomes a heading. Blocks while Docling runs,
    so call it from a worker thread.

    Args:
        data: The bytes of the file.
        filename: The name it was uploaded under. Its extension picks the reader.
        max_bytes: The largest file accepted.
        max_pages: The most pages accepted. Applies to a PDF.

    Returns:
        The document, with its headings, paragraphs, tables and, for a PDF,
        the page and rectangle of each.

    Raises:
        ParseError: With code ``UNSUPPORTED_TYPE``, ``TOO_LARGE``,
            ``TOO_MANY_PAGES``, ``UNREADABLE`` or ``MODELS_MISSING``.
    """
    kind = file_type(filename)
    if len(data) > max_bytes:
        raise ParseError(
            "TOO_LARGE",
            f"The file is {len(data)} bytes. The limit is {max_bytes} bytes.",
        )
    source = DocumentStream(
        name=f"{PurePath(filename).stem or 'file'}{_DOCLING_SUFFIX[kind]}",
        stream=io.BytesIO(data),
    )
    try:
        # One conversion at a time: the converter's models are not shared safely.
        with _convert_lock:
            result = _converter().convert(
                source, max_file_size=max_bytes, max_num_pages=max_pages
            )
    except LocalEntryNotFoundError as error:
        raise ParseError(
            "MODELS_MISSING",
            "The models that read a PDF are not available on the server.",
        ) from error
    except ConversionError as error:
        # Docling reports its page limit only in the message of this error.
        if "max_num_pages" in str(error):
            raise ParseError(
                "TOO_MANY_PAGES",
                f"The document has more than {max_pages} pages.",
            ) from error
        raise ParseError(
            "UNREADABLE", "The file could not be read as the type its name gives."
        ) from error
    return result.document


def dump_parse(document: DoclingDocument) -> bytes:
    """Serialize a parsed document for storage beside its upload."""
    return document.model_dump_json().encode("utf-8")


def load_parse(data: bytes) -> DoclingDocument:
    """Read back a document stored by ``dump_parse``."""
    return DoclingDocument.model_validate_json(data)


def item_position(item: object) -> ItemPosition:
    """Describe where one element of a parsed document sits.

    Args:
        item: A text or table element of a Docling document.

    Returns:
        The element's address and label, and its page and rectangle when the
        parse recorded them. Only a PDF has them.
    """
    provenance = getattr(item, "prov", None) or []
    page: int | None = None
    box: Box | None = None
    if provenance:
        first = provenance[0]
        page = int(first.page_no)
        box = Box(
            left=float(first.bbox.l),
            top=float(first.bbox.t),
            right=float(first.bbox.r),
            bottom=float(first.bbox.b),
            origin=(
                "TOP_LEFT"
                if str(first.bbox.coord_origin.value) == "TOPLEFT"
                else "BOTTOM_LEFT"
            ),
        )
    label = getattr(item, "label", "")
    return ItemPosition(
        reference=str(getattr(item, "self_ref", "")),
        label=str(getattr(label, "value", label)),
        page=page,
        box=box,
    )


def page_count(document: DoclingDocument) -> int:
    """Return how many pages the parse recorded. 0 for a file type without pages."""
    return len(document.pages)


def title_of(document: DoclingDocument) -> str | None:
    """Return the text of the document's title element, if the parse found one."""
    for item in document.texts:
        if getattr(item.label, "value", item.label) == "title" and item.text.strip():
            return item.text.strip()
    return None
