from uuid import UUID, uuid4

import anyio
import pytest
from sqlalchemy import select, text

from app.db.blobs import blob_store, content_hash
from app.db.engine import get_engine, session_factory
from app.db.models import InstanceChunk
from app.domain.experience import ExperienceCreate
from app.domain.item import Item
from app.domain.operation import OperationError
from app.domain.principal import FIXED_PRINCIPAL
from app.retrieval.parsing import load_parse
from app.services import experiences, ingest, items, operations
from app.services.ingest import PARSE_SUFFIX, run_ingest
from tests.fakes import FakeEmbedder, FakeProfiler, count
from tests.fixtures import samples

pytestmark = pytest.mark.anyio

LEASE = samples.MARKDOWN.encode()


async def upload(filename: str, data: bytes) -> tuple[UUID, UUID, UUID]:
    """Create an experience and upload one file. Returns experience, item, operation."""
    experience = await experiences.create_experience(
        FIXED_PRINCIPAL, ExperienceCreate(experienceType="loan_application")
    )
    operation, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience.id, filename=filename, data=data
    )
    assert operation.metadata.item_id is not None
    return experience.id, operation.metadata.item_id, operation.id


async def failure(operation_id: UUID) -> OperationError:
    operation = await operations.get_operation(FIXED_PRINCIPAL, operation_id)
    assert operation.done is True
    assert isinstance(operation.result, OperationError)
    return operation.result


async def test_an_ingest_stores_chunks_a_profile_and_the_parse(
    db: None, fakes: None
) -> None:
    experience_id, item_id, operation_id = await upload("lease.md", LEASE)

    await run_ingest(operation_id)

    operation = await operations.get_operation(FIXED_PRINCIPAL, operation_id)
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id)
    async with session_factory()() as session:
        chunks = list(
            await session.scalars(
                select(InstanceChunk)
                .where(InstanceChunk.item_id == item_id)
                .order_by(InstanceChunk.position)
            )
        )
    assert operation.done is True
    assert isinstance(operation.result, Item)
    assert operation.metadata.state == "SUCCEEDED"
    assert (item.state, item.review_required) == ("READY", False)
    assert [chunk.position for chunk in chunks] == [0, 1, 2]
    rent = chunks[1]
    assert rent.text.startswith("The monthly rent is 1,450 dollars")
    assert rent.embedded_text.startswith("Lease Agreement\nRent\n")
    assert rent.locator["headings"] == ["Lease Agreement", "Rent"]
    assert rent.embedding_model == "fake-embedder"
    assert rent.chunker_settings["max_tokens"] == 64
    assert rent.profile_schema_version == 2
    assert {(chunk.experience_id, chunk.org_id) for chunk in chunks} == {
        (experience_id, FIXED_PRINCIPAL.org_id)
    }
    stored = blob_store().read(item.content_hash, PARSE_SUFFIX)
    assert any("1,450 dollars" in piece.text for piece in load_parse(stored).texts)


async def test_a_failing_embedder_fails_the_operation_and_leaves_no_chunk(
    db: None, fakes: None, embedder: FakeEmbedder
) -> None:
    experience_id, item_id, operation_id = await upload("lease.md", LEASE)
    embedder.fail_documents = True

    await run_ingest(operation_id)

    error = await failure(operation_id)
    operation = await operations.get_operation(FIXED_PRINCIPAL, operation_id)
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id)
    assert error.code == "EMBEDDING_FAILED"
    assert error.message == "The text could not be turned into vectors."
    assert "RuntimeError" not in error.message
    assert operation.metadata.state == "FAILED"
    assert operation.metadata.end_time is not None
    assert item.state == "FAILED"
    assert await count("instance_chunk", item_id=item_id) == 0


async def test_a_file_that_cannot_be_read_fails_with_the_parsers_code(
    db: None, fakes: None, profiler: FakeProfiler
) -> None:
    _, item_id, operation_id = await upload("stub.pdf", b"%PDF-1.4 not really")

    await run_ingest(operation_id)

    assert (await failure(operation_id)).code == "UNREADABLE"
    assert profiler.texts == []
    assert await count("instance_chunk", item_id=item_id) == 0


async def test_a_file_with_no_text_fails_as_no_text(db: None, fakes: None) -> None:
    _, _, operation_id = await upload("blank.txt", b"   \n\n  \n")

    await run_ingest(operation_id)

    assert (await failure(operation_id)).code == "NO_TEXT"


async def test_a_profiler_that_never_answers_leaves_a_searchable_item_for_review(
    db: None, fakes: None, profiler: FakeProfiler
) -> None:
    experience_id, item_id, operation_id = await upload("lease.md", LEASE)
    profiler.fail_with = "INVALID_OUTPUT"

    await run_ingest(operation_id)

    operation = await operations.get_operation(FIXED_PRINCIPAL, operation_id)
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id)
    profile = await items.get_profile(FIXED_PRINCIPAL, experience_id, item_id)
    assert operation.metadata.state == "SUCCEEDED"
    assert (item.state, item.review_required) == ("READY", True)
    assert profile.profile_error == "INVALID_OUTPUT"
    assert profile.title == "Lease Agreement"
    assert profile.sections
    assert profile.document_kind is None
    assert profile.summary is None
    assert await count("instance_chunk", item_id=item_id) == 3


async def test_the_profiler_is_sent_the_documents_text_and_nothing_else(
    db: None, fakes: None, profiler: FakeProfiler
) -> None:
    _, _, operation_id = await upload("bill.txt", samples.TEXT.encode())

    await run_ingest(operation_id)

    assert len(profiler.texts) == 1
    assert samples.PLANTED_INSTRUCTION in profiler.texts[0]
    assert "Utility bill" in profiler.texts[0]


async def test_an_operation_runs_once(
    db: None, fakes: None, embedder: FakeEmbedder
) -> None:
    _, _, operation_id = await upload("lease.md", LEASE)

    await run_ingest(operation_id)
    await run_ingest(operation_id)
    await run_ingest(uuid4())

    assert embedder.document_calls == 1


async def test_operations_a_restart_interrupted_are_failed_at_start(
    db: None, fakes: None
) -> None:
    experience_id, pending_item, pending = await upload("lease.md", LEASE)
    _, running_item, running = await upload("bill.txt", samples.TEXT.encode())
    _, _, finished = await upload("note.txt", b"A finished note.")
    await run_ingest(finished)
    async with get_engine().begin() as connection:
        await connection.execute(
            text("UPDATE operation SET state = 'RUNNING' WHERE id = :id"),
            {"id": running},
        )

    marked = await operations.fail_interrupted_operations()

    assert marked == 2
    for operation_id in (pending, running):
        error = await failure(operation_id)
        assert error.code == "INTERRUPTED"
        assert "Upload the file again" in error.message
    kept = await operations.get_operation(FIXED_PRINCIPAL, finished)
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, pending_item)
    assert kept.metadata.state == "SUCCEEDED"
    assert item.state == "FAILED"
    assert await count("instance_item", id=running_item, state="FAILED") == 1
    assert await operations.fail_interrupted_operations() == 0


async def test_an_item_deleted_while_it_is_profiled_leaves_nothing_behind(
    db: None, fakes: None, profiler: FakeProfiler
) -> None:
    experience_id, item_id, operation_id = await upload("lease.md", LEASE)
    digest = content_hash(LEASE)

    async def delete_it() -> None:
        await items.delete_item(FIXED_PRINCIPAL, experience_id, item_id)

    profiler.before_answer = delete_it

    await run_ingest(operation_id)

    store = blob_store()
    assert (store.exists(digest), store.exists(digest, PARSE_SUFFIX)) == (False, False)
    assert await count("instance_item", id=item_id) == 0
    assert await count("instance_chunk", item_id=item_id) == 0


async def test_an_item_deleted_while_it_is_parsed_is_not_sent_to_the_model(
    db: None, fakes: None, profiler: FakeProfiler, monkeypatch: pytest.MonkeyPatch
) -> None:
    experience_id, item_id, operation_id = await upload("lease.md", LEASE)
    digest = content_hash(LEASE)
    real_parse = ingest.parse

    def parse_then_delete(*args: object, **kwargs: object) -> object:
        document = real_parse(*args, **kwargs)  # type: ignore[arg-type]
        anyio.from_thread.run(
            items.delete_item, FIXED_PRINCIPAL, experience_id, item_id
        )
        return document

    monkeypatch.setattr(ingest, "parse", parse_then_delete)

    await run_ingest(operation_id)

    assert profiler.texts == []
    assert not blob_store().exists(digest)
    assert not blob_store().exists(digest, PARSE_SUFFIX)


async def test_an_operation_closed_meanwhile_keeps_the_state_it_was_given(
    db: None, fakes: None, profiler: FakeProfiler
) -> None:
    experience_id, item_id, operation_id = await upload("lease.md", LEASE)

    async def restart() -> None:
        await operations.fail_interrupted_operations()

    profiler.before_answer = restart

    await run_ingest(operation_id)

    error = await failure(operation_id)
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id)
    assert error.code == "INTERRUPTED"
    assert item.state == "FAILED"
    assert await count("instance_chunk", item_id=item_id) == 0
