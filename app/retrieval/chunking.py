"""Split a parsed document into chunks that fit the embedder."""

import hashlib
from functools import lru_cache
from importlib.metadata import version
from typing import Any

from docling_core.transforms.chunker.doc_chunk import DocChunk
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from docling_core.types.doc.document import DoclingDocument
from pydantic import BaseModel, ConfigDict
from transformers import AutoTokenizer

from app.domain.locator import ChunkLocator
from app.retrieval.parsing import item_position


class Chunk(BaseModel):
    """One piece of a document, ready to embed and store."""

    model_config = ConfigDict(frozen=True)

    position: int
    text: str
    embedded_text: str
    content_hash: str
    locator: ChunkLocator


@lru_cache
def _chunker(tokenizer_model: str, max_tokens: int) -> HybridChunker:
    tokenizer = HuggingFaceTokenizer(
        tokenizer=AutoTokenizer.from_pretrained(tokenizer_model),
        max_tokens=max_tokens,
    )
    return HybridChunker(tokenizer=tokenizer)


def chunker_settings(tokenizer_model: str, max_tokens: int) -> dict[str, Any]:
    """Return what decides how a document is split, for storage on each chunk.

    Two chunks with equal settings were split the same way.
    """
    return {
        "chunker": "docling_core.HybridChunker",
        "docling_core": version("docling-core"),
        "tokenizer": tokenizer_model,
        "max_tokens": max_tokens,
    }


def chunk_document(
    document: DoclingDocument, *, tokenizer_model: str, max_tokens: int
) -> list[Chunk]:
    """Split a parsed document along its structure.

    A chunk is split only when it exceeds ``max_tokens``, and small neighbours
    under one heading are merged. A table split across chunks repeats its
    header in each.

    Args:
        document: A document from ``parse``.
        tokenizer_model: The embedder's Hugging Face repository. Tokens are
            counted with its tokenizer, so no chunk exceeds what the embedder reads.
        max_tokens: The most tokens a chunk may hold, headings included.

    Returns:
        The chunks in reading order. Each carries the text as displayed, the
        text as embedded, which has the section headings in front, and where
        its text came from in the parse.
    """
    chunker = _chunker(tokenizer_model, max_tokens)
    chunks: list[Chunk] = []
    for position, raw in enumerate(chunker.chunk(document)):
        meta = DocChunk.model_validate(raw).meta
        items = [item_position(item) for item in meta.doc_items]
        embedded_text = chunker.contextualize(raw)
        chunks.append(
            Chunk(
                position=position,
                text=raw.text,
                embedded_text=embedded_text,
                content_hash=hashlib.sha256(embedded_text.encode("utf-8")).hexdigest(),
                locator=ChunkLocator(
                    headings=list(meta.headings or []),
                    items=items,
                    pages=sorted({item.page for item in items if item.page}),
                ),
            )
        )
    return chunks


def count_tokens(text: str, *, tokenizer_model: str, max_tokens: int) -> int:
    """Count the tokens of ``text`` the way the chunker counts them."""
    return int(_chunker(tokenizer_model, max_tokens).tokenizer.count_tokens(text))
