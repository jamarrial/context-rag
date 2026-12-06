"""Read an uploaded file and make it searchable.

One run parses the file, profiles it, splits it into chunks, embeds them and
stores everything in one transaction. A run never raises: it records how it
ended on its operation.
"""

import logging
from functools import partial
from uuid import UUID

from anyio import to_thread
from docling_core.types.doc.document import DoclingDocument

from app.db import repositories
from app.db.blobs import blob_store
from app.db.engine import session_factory
from app.db.models import InstanceChunk, InstanceItem
from app.db.models import Operation as OperationRow
from app.domain.limits import INGEST_LIMITS, IngestLimits
from app.domain.profile import PROFILE_SCHEMA_VERSION
from app.domain.states import ItemStatus, OperationStatus
from app.retrieval.chunking import Chunk, chunk_document, chunker_settings
from app.retrieval.parsing import ParseError, dump_parse, parse
from app.services.profiling import ProfileResult, UploadFacts, build_profile
from app.services.runtime import Runtime, get_runtime

PARSE_SUFFIX = ".parse.json"
logger = logging.getLogger(__name__)


class IngestError(Exception):
    """An ingest cannot finish. ``code`` and ``detail`` go on its operation."""

    def __init__(self, code: str, detail: str) -> None:
        """Record why the ingest stopped."""
        super().__init__(detail)
        self.code = code
        self.detail = detail


async def _start(operation_id: UUID) -> InstanceItem | None:
    """Mark the operation running and return the item it works on."""
    async with session_factory()() as session:
        operation = await session.get(OperationRow, operation_id)
        if operation is None or operation.status != OperationStatus.PENDING:
            return None
        item = (
            await session.get(InstanceItem, operation.item_id)
            if operation.item_id
            else None
        )
        if item is None:
            return None
        operation.status = OperationStatus.RUNNING
        operation.started_at = repositories.now()
        await session.commit()
        return item


async def _fail(operation_id: UUID, item_id: UUID, code: str, detail: str) -> None:
    async with session_factory()() as session:
        operation = await session.get(OperationRow, operation_id)
        item = await session.get(InstanceItem, item_id)
        if operation is not None:
            operation.status = OperationStatus.FAILED
            operation.error_code = code
            operation.error_detail = detail
            operation.finished_at = repositories.now()
        if item is not None:
            item.status = ItemStatus.FAILED
        await session.commit()


async def _store(
    operation_id: UUID,
    item_id: UUID,
    chunks: list[Chunk],
    vectors: list[list[float]],
    profiled: ProfileResult,
    runtime: Runtime,
) -> None:
    """Write the chunks and the item's final state in one transaction."""
    settings = chunker_settings(runtime.tokenizer_model, runtime.max_chunk_tokens)
    async with session_factory()() as session:
        item = await session.get(InstanceItem, item_id)
        operation = await session.get(OperationRow, operation_id)
        if item is None or operation is None:
            return
        await repositories.delete_chunks(session, item_id)
        session.add_all(
            InstanceChunk(
                item_id=item.id,
                experience_id=item.experience_id,
                org_id=item.org_id,
                position=chunk.position,
                locator=chunk.locator.model_dump(mode="json"),
                text=chunk.text,
                embedded_text=chunk.embedded_text,
                content_hash=chunk.content_hash,
                embedding=vector,
                embedding_model=runtime.embedder.model_name,
                chunker_settings=settings,
                profile_schema_version=PROFILE_SCHEMA_VERSION,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        )
        item.profile = profiled.profile.model_dump(mode="json")
        item.profile_raw = profiled.raw
        item.profile_schema_version = PROFILE_SCHEMA_VERSION
        item.needs_review = profiled.needs_review
        item.status = ItemStatus.READY
        operation.status = OperationStatus.SUCCEEDED
        operation.finished_at = repositories.now()
        await session.commit()


async def _ingest(
    operation_id: UUID, item: InstanceItem, runtime: Runtime, limits: IngestLimits
) -> None:
    store = blob_store()
    data = await to_thread.run_sync(store.read, item.content_hash)
    try:
        document: DoclingDocument = await to_thread.run_sync(
            partial(
                parse,
                data,
                item.title,
                max_bytes=limits.max_upload_bytes,
                max_pages=limits.max_pages,
            )
        )
    except ParseError as error:
        raise IngestError(error.code, error.detail) from error
    await to_thread.run_sync(
        store.write, item.content_hash, PARSE_SUFFIX, dump_parse(document)
    )
    profiled = await build_profile(
        document,
        UploadFacts(
            media_type=item.media_type,
            size_bytes=item.size_bytes,
            content_hash=item.content_hash,
        ),
        call=runtime.profile_call,
        limits=limits,
    )
    chunks = await to_thread.run_sync(
        partial(
            chunk_document,
            document,
            tokenizer_model=runtime.tokenizer_model,
            max_tokens=runtime.max_chunk_tokens,
        )
    )
    if not chunks:
        raise IngestError("no_text", "No text could be read from the file.")
    try:
        vectors = await to_thread.run_sync(
            runtime.embedder.embed_documents, [chunk.embedded_text for chunk in chunks]
        )
    except Exception as error:
        raise IngestError(
            "embedding_failed",
            f"The text could not be embedded ({type(error).__name__}).",
        ) from error
    await _store(operation_id, item.id, chunks, vectors, profiled, runtime)


async def run_ingest(
    operation_id: UUID, *, limits: IngestLimits = INGEST_LIMITS
) -> None:
    """Carry out one ingest operation from start to end.

    The operation must be pending. It ends as ``succeeded`` with the item
    ``ready``, or as ``failed`` with a code and the item ``failed``. A failed
    ingest leaves no chunks. The parser and the embedder run in worker
    threads, so other requests are served meanwhile.

    Args:
        operation_id: An operation returned by ``upload_item``.
        limits: The page limit, the profiler's budget and its retries.
    """
    item = await _start(operation_id)
    if item is None:
        return
    try:
        await _ingest(operation_id, item, get_runtime(), limits)
    except IngestError as error:
        await _fail(operation_id, item.id, error.code, error.detail)
    except Exception as error:
        logger.exception("Ingest operation %s failed", operation_id)
        await _fail(
            operation_id,
            item.id,
            "internal_error",
            f"The file could not be processed ({type(error).__name__}).",
        )
