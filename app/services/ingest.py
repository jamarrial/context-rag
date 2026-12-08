"""Read an uploaded file and make it searchable.

One run parses the file, profiles it, splits it into chunks, embeds them and
stores everything in one transaction. A run records how it ended on its
operation and raises nothing.
"""

import logging
from functools import partial
from uuid import UUID

from anyio import to_thread
from docling_core.types.doc.document import DoclingDocument

from app.db import repositories
from app.db.blobs import BlobStore, blob_store
from app.db.engine import session_factory
from app.db.models import InstanceChunk, InstanceItem
from app.db.models import Operation as OperationRow
from app.domain.limits import INGEST_LIMITS, IngestLimits
from app.domain.profile import PROFILE_SCHEMA_VERSION
from app.domain.states import ItemState, OperationErrorCode, OperationState
from app.retrieval.chunking import Chunk, chunk_document, chunker_settings
from app.retrieval.parsing import ParseError, dump_parse, parse
from app.services.profiling import ProfileResult, UploadFacts, build_profile
from app.services.runtime import Runtime, get_runtime

PARSE_SUFFIX = ".parse.json"
logger = logging.getLogger(__name__)


class IngestError(Exception):
    """An ingest cannot finish. ``code`` and ``message`` go on its operation."""

    def __init__(self, code: OperationErrorCode, message: str) -> None:
        """Record why the ingest stopped, in words for the caller."""
        super().__init__(message)
        self.code = code
        self.message = message


class _ItemGoneError(Exception):
    """The item was deleted while its ingest ran."""


async def _start(operation_id: UUID) -> InstanceItem | None:
    """Mark the operation running and return the item it works on."""
    async with session_factory()() as session:
        operation = await session.get(OperationRow, operation_id)
        if operation is None or operation.state != OperationState.PENDING:
            return None
        item = (
            await session.get(InstanceItem, operation.item_id)
            if operation.item_id
            else None
        )
        if item is None:
            return None
        operation.state = OperationState.RUNNING
        operation.start_time = repositories.now()
        await session.commit()
        return item


async def _fail(
    operation_id: UUID, item_id: UUID, code: OperationErrorCode, message: str
) -> None:
    """Record a failure, unless the operation has already been closed."""
    async with session_factory()() as session:
        item = await repositories.item_for_update(session, item_id)
        operation = await session.get(OperationRow, operation_id)
        if operation is None or operation.state != OperationState.RUNNING:
            return
        operation.state = OperationState.FAILED
        operation.error_code = code
        operation.error_message = message
        operation.end_time = repositories.now()
        if item is not None:
            item.state = ItemState.FAILED
        await session.commit()


async def _remove_orphaned_files(content_hash: str) -> None:
    """Delete the files of an upload that no item holds any more."""
    async with session_factory()() as session:
        await repositories.lock_content_hash(session, content_hash)
        if not await repositories.items_with_hash(session, content_hash):
            await to_thread.run_sync(blob_store().delete, content_hash)
        await session.commit()


async def _require_item(item_id: UUID) -> None:
    async with session_factory()() as session:
        if await session.get(InstanceItem, item_id) is None:
            raise _ItemGoneError


async def _store(
    operation_id: UUID,
    item_id: UUID,
    chunks: list[Chunk],
    vectors: list[list[float]],
    profiled: ProfileResult,
    runtime: Runtime,
) -> None:
    """Write the chunks and the item's final state in one transaction.

    Nothing is written unless the operation is still running: an operation
    that was closed meanwhile keeps the state it was given.
    """
    settings = chunker_settings(runtime.tokenizer_model, runtime.max_chunk_tokens)
    async with session_factory()() as session:
        # The item's row is held, so no second ingest stores chunks beside these.
        item = await repositories.item_for_update(session, item_id)
        if item is None:
            raise _ItemGoneError
        operation = await session.get(OperationRow, operation_id)
        if operation is None or operation.state != OperationState.RUNNING:
            return
        await repositories.delete_chunks(session, item.org_id, item_id)
        session.add_all(
            InstanceChunk(
                item_id=item.id,
                experience_id=item.experience_id,
                org_id=item.org_id,
                position=chunk.position,
                locator=chunk.locator.model_dump(mode="json", by_alias=False),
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
        # Stored under Python's field names, whatever the API calls them.
        item.profile = profiled.profile.model_dump(mode="json", by_alias=False)
        item.profile_raw = profiled.raw
        item.profile_schema_version = PROFILE_SCHEMA_VERSION
        item.review_required = profiled.review_required
        item.state = ItemState.READY
        operation.state = OperationState.SUCCEEDED
        operation.end_time = repositories.now()
        await session.commit()


def _write_parse(
    store: BlobStore, content_hash: str, document: DoclingDocument
) -> None:
    store.write(content_hash, PARSE_SUFFIX, dump_parse(document))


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
        if error.code == OperationErrorCode.MODELS_MISSING:
            logger.error(
                "The models that read a PDF are not downloaded. "
                "Run `uv run poe models`."
            )
        raise IngestError(OperationErrorCode(error.code), error.detail) from error
    # A document deleted while it was parsed is not stored and not sent to a model.
    await _require_item(item.id)
    await to_thread.run_sync(_write_parse, store, item.content_hash, document)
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
        raise IngestError(
            OperationErrorCode.NO_TEXT, "No text could be read from the file."
        )
    try:
        vectors = await to_thread.run_sync(
            runtime.embedder.embed_documents, [chunk.embedded_text for chunk in chunks]
        )
    except Exception as error:
        logger.exception("Embedding failed for operation %s", operation_id)
        raise IngestError(
            OperationErrorCode.EMBEDDING_FAILED,
            "The text could not be turned into vectors.",
        ) from error
    await _store(operation_id, item.id, chunks, vectors, profiled, runtime)


async def run_ingest(
    operation_id: UUID, *, limits: IngestLimits = INGEST_LIMITS
) -> None:
    """Carry out one ingest operation from start to end.

    The operation must be pending. It ends as ``succeeded`` with the item
    ``ready``, or as ``failed`` with a code and the item ``failed``. A failed
    ingest leaves no chunks. If the item is deleted while this runs, nothing
    is stored and the files this run wrote are removed. The parser and the
    embedder run in worker threads, so other requests are served meanwhile.

    This never raises. If the database cannot be reached, the operation stays
    unfinished, and the same upload may start it again once it is stale.

    Args:
        operation_id: An operation returned by ``upload_item``.
        limits: The page limit, the profiler's budget and its retries.
    """
    try:
        item = await _start(operation_id)
        if item is None:
            return
        try:
            await _ingest(operation_id, item, get_runtime(), limits)
        except _ItemGoneError:
            await _remove_orphaned_files(item.content_hash)
        except IngestError as error:
            await _fail(operation_id, item.id, error.code, error.message)
        except Exception:
            logger.exception("Ingest operation %s failed", operation_id)
            await _fail(
                operation_id,
                item.id,
                OperationErrorCode.INTERNAL_ERROR,
                "The file could not be processed.",
            )
    except Exception:
        logger.exception(
            "Ingest operation %s could not record its result", operation_id
        )
