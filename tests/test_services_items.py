from datetime import date
from uuid import UUID, uuid4

import anyio
import pytest
from sqlalchemy import text

from app.db.blobs import blob_store, content_hash
from app.db.engine import get_engine
from app.domain.errors import (
    NotFoundError,
    RefusedError,
    TooLargeError,
    UnsupportedTypeError,
)
from app.domain.experience import ExperienceCreate
from app.domain.item import Item
from app.domain.limits import IngestLimits
from app.domain.operation import Operation, OperationError
from app.domain.principal import FIXED_PRINCIPAL
from app.services import experiences, items, operations
from app.services.ingest import PARSE_SUFFIX, run_ingest
from tests.fakes import FakeEmbedder, FakeProfiler, count, second_organization
from tests.fixtures import samples

pytestmark = pytest.mark.anyio

LEASE = samples.MARKDOWN.encode()


async def new_experience() -> UUID:
    created = await experiences.create_experience(
        FIXED_PRINCIPAL, ExperienceCreate(experienceType="loan_application")
    )
    return created.id


async def upload(
    experience_id: UUID, filename: str = "lease.md", data: bytes = LEASE
) -> Operation:
    operation, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename=filename, data=data
    )
    return operation


def item_id(operation: Operation) -> UUID:
    assert operation.metadata.item_id is not None
    return operation.metadata.item_id


async def test_an_upload_returns_a_pending_operation_that_names_its_item(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()

    operation, started = await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="uploads/lease.md",
        data=LEASE,
        item_date=date(2026, 1, 1),
    )
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id(operation))

    assert started is True
    assert (operation.done, operation.result) == (False, None)
    assert operation.metadata.state == "PENDING"
    assert operation.metadata.type == "INGEST"
    assert (item.state, item.type, item.title) == ("PENDING", "DOCUMENT", "lease.md")
    assert item.media_type == "text/markdown"
    assert item.size_bytes == len(LEASE)
    assert item.content_hash == content_hash(LEASE)
    assert item.item_date == date(2026, 1, 1)
    assert blob_store().read(item.content_hash) == LEASE


async def test_a_finished_operation_holds_its_item(db: None, fakes: None) -> None:
    experience_id = await new_experience()
    started = await upload(experience_id)

    await run_ingest(started.id)
    finished = await operations.get_operation(FIXED_PRINCIPAL, started.id)

    assert finished.done is True
    assert isinstance(finished.result, Item)
    assert finished.result.id == item_id(started)
    assert finished.result.state == "READY"
    assert finished.metadata.state == "SUCCEEDED"
    assert finished.metadata.start_time is not None
    assert finished.metadata.end_time is not None


async def test_the_same_bytes_twice_give_one_item_one_operation_one_model_call(
    db: None, fakes: None, profiler: FakeProfiler
) -> None:
    experience_id = await new_experience()
    first = await upload(experience_id)
    await run_ingest(first.id)

    second, started = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="renamed.md", data=LEASE
    )

    assert started is False
    assert second.id == first.id
    assert second.done is True
    assert isinstance(second.result, Item)
    assert second.result.id == item_id(first)
    assert await count("instance_item", experience_id=experience_id) == 1
    assert await count("operation", item_id=item_id(first)) == 1
    assert len(profiler.texts) == 1


async def test_the_same_bytes_while_the_first_upload_is_pending_start_nothing(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    first = await upload(experience_id)

    second, started = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )

    assert started is False
    assert second.id == first.id
    assert second.done is False


async def test_a_failed_ingest_runs_again_on_the_same_item_when_uploaded_again(
    db: None, fakes: None, embedder: FakeEmbedder
) -> None:
    experience_id = await new_experience()
    first = await upload(experience_id)
    embedder.fail_documents = True
    await run_ingest(first.id)
    embedder.fail_documents = False

    second, started = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    await run_ingest(second.id)

    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id(first))
    assert started is True
    assert item_id(second) == item_id(first)
    assert second.id != first.id
    assert item.state == "READY"
    assert await count("operation", item_id=item_id(first)) == 2
    assert await count("instance_chunk", item_id=item_id(first)) == 3


@pytest.mark.parametrize(
    ("filename", "data", "error", "code"),
    [
        ("sheet.xlsx", b"PK", UnsupportedTypeError, "UNSUPPORTED_TYPE"),
        ("lease.md", b"x" * 101, TooLargeError, "TOO_LARGE"),
        ("lease.md", b"", RefusedError, "EMPTY_FILE"),
    ],
)
async def test_a_refused_upload_stores_nothing(
    db: None,
    fakes: None,
    filename: str,
    data: bytes,
    error: type[RefusedError],
    code: str,
) -> None:
    experience_id = await new_experience()

    with pytest.raises(error) as raised:
        await items.upload_item(
            FIXED_PRINCIPAL,
            experience_id,
            filename=filename,
            data=data,
            limits=IngestLimits(max_upload_bytes=100),
        )

    assert raised.value.code == code
    assert await count("instance_item", experience_id=experience_id) == 0
    assert await count("operation") == 0
    assert not data or not blob_store().exists(content_hash(data))


async def test_the_routes_under_a_deleted_experience_find_nothing_until_it_is_restored(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    first = await upload(experience_id)
    await run_ingest(first.id)
    await experiences.delete_experience(FIXED_PRINCIPAL, experience_id)

    for missing in (uuid4(), experience_id):
        with pytest.raises(NotFoundError) as raised:
            await upload(missing, "bill.txt", samples.TEXT.encode())
        assert raised.value.code == "EXPERIENCE_NOT_FOUND"
    for call in (items.get_item, items.get_profile, items.delete_item):
        with pytest.raises(NotFoundError):
            await call(FIXED_PRINCIPAL, experience_id, item_id(first))
    with pytest.raises(NotFoundError):
        await items.list_items(
            FIXED_PRINCIPAL, experience_id, page_size=5, page_token=None
        )

    await experiences.undelete_experience(FIXED_PRINCIPAL, experience_id)
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id(first))

    assert item.state == "READY"
    assert await count("instance_chunk", item_id=item.id) == 3


async def test_an_operation_still_holds_the_item_of_a_deleted_experience(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    first = await upload(experience_id)
    await run_ingest(first.id)
    await experiences.delete_experience(FIXED_PRINCIPAL, experience_id)

    operation = await operations.get_operation(FIXED_PRINCIPAL, first.id)

    assert isinstance(operation.result, Item)
    assert operation.result.id == item_id(first)


async def test_a_profile_is_read_apart_from_its_item_once_the_item_is_ready(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    operation = await upload(experience_id)
    with pytest.raises(NotFoundError) as before:
        await items.get_profile(FIXED_PRINCIPAL, experience_id, item_id(operation))

    await run_ingest(operation.id)
    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id(operation))
    profile = await items.get_profile(
        FIXED_PRINCIPAL, experience_id, item_id(operation)
    )

    assert before.value.code == "PROFILE_NOT_FOUND"
    assert "profile" not in type(item).model_fields
    assert profile.title == "Lease Agreement"
    assert profile.profiled_by == "fake:profiler"
    assert profile.schema_version == 2
    with pytest.raises(NotFoundError) as raised:
        await items.get_item(FIXED_PRINCIPAL, experience_id, uuid4())
    assert raised.value.code == "ITEM_NOT_FOUND"


async def test_a_profile_is_stored_under_python_names_with_uppercase_values(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    operation = await upload(experience_id)
    await run_ingest(operation.id)

    async with get_engine().connect() as connection:
        stored = await connection.scalar(
            text("SELECT profile FROM instance_item WHERE id = :id"),
            {"id": item_id(operation)},
        )
        locator = await connection.scalar(
            text("SELECT locator FROM instance_chunk WHERE item_id = :id LIMIT 1"),
            {"id": item_id(operation)},
        )

    assert {"schema_version", "title_source", "text_character_count"} <= set(stored)
    assert not any(key != key.lower() for key in stored)
    assert (stored["layer"], stored["title_source"]) == ("INSTANCE", "PARSE")
    assert stored["document_kind"] == "OTHER"
    assert set(locator) == {"headings", "items", "pages"}
    assert "reference" in locator["items"][0]


async def test_a_profile_in_an_older_shape_is_not_returned(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    operation = await upload(experience_id)
    await run_ingest(operation.id)
    async with get_engine().begin() as connection:
        await connection.execute(
            text("UPDATE instance_item SET profile_schema_version = 1 WHERE id = :id"),
            {"id": item_id(operation)},
        )

    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id(operation))
    with pytest.raises(NotFoundError) as raised:
        await items.get_profile(FIXED_PRINCIPAL, experience_id, item_id(operation))

    assert item.state == "READY"
    assert raised.value.code == "PROFILE_NOT_FOUND"


async def test_items_are_paged_newest_first(db: None, fakes: None) -> None:
    experience_id = await new_experience()
    uploaded = [
        item_id(await upload(experience_id, f"note-{n}.txt", f"Note {n}".encode()))
        for n in range(3)
    ]

    first = await items.list_items(
        FIXED_PRINCIPAL, experience_id, page_size=2, page_token=None
    )
    second = await items.list_items(
        FIXED_PRINCIPAL, experience_id, page_size=2, page_token=first.next_page_token
    )

    assert [item.id for item in [*first.results, *second.results]] == uploaded[::-1]
    assert second.next_page_token is None


async def test_a_shared_file_is_deleted_with_the_last_item_that_holds_it(
    db: None, fakes: None
) -> None:
    one, two = await new_experience(), await new_experience()
    first, second = await upload(one), await upload(two)
    await run_ingest(first.id)
    await run_ingest(second.id)
    digest = content_hash(LEASE)
    store = blob_store()

    await items.delete_item(FIXED_PRINCIPAL, one, item_id(first))
    kept = (store.exists(digest), store.exists(digest, PARSE_SUFFIX))
    await items.delete_item(FIXED_PRINCIPAL, two, item_id(second))

    assert kept == (True, True)
    assert (store.exists(digest), store.exists(digest, PARSE_SUFFIX)) == (False, False)
    assert await count("instance_item") == 0
    assert await count("instance_chunk") == 0
    assert await count("operation") == 0
    with pytest.raises(NotFoundError):
        await items.delete_item(FIXED_PRINCIPAL, two, item_id(second))


async def test_a_retry_takes_the_name_and_the_date_of_the_new_upload(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    wrong = await upload(experience_id, "lease.pdf")
    await run_ingest(wrong.id)
    failed = await operations.get_operation(FIXED_PRINCIPAL, wrong.id)

    right, started = await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="lease.md",
        data=LEASE,
        item_date=date(2026, 1, 1),
    )
    await run_ingest(right.id)

    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id(wrong))
    assert failed.done is True
    assert isinstance(failed.result, OperationError)
    assert failed.result.code == "UNREADABLE"
    assert started is True
    assert item_id(right) == item_id(wrong)
    assert (item.title, item.media_type) == ("lease.md", "text/markdown")
    assert item.item_date == date(2026, 1, 1)
    assert item.state == "READY"


async def test_a_very_long_name_keeps_its_extension(db: None, fakes: None) -> None:
    experience_id = await new_experience()

    operation = await upload(experience_id, f"{'n' * 600}.md")
    await run_ingest(operation.id)

    item = await items.get_item(FIXED_PRINCIPAL, experience_id, item_id(operation))
    assert len(item.title) == 500
    assert item.title.endswith(".md")
    assert item.state == "READY"


async def test_the_new_operation_is_handed_to_the_scheduler(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    scheduled: list[UUID] = []

    first, _ = await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="lease.md",
        data=LEASE,
        schedule=scheduled.append,
    )
    await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="lease.md",
        data=LEASE,
        schedule=scheduled.append,
    )

    assert scheduled == [first.id]


async def test_two_retries_at_once_start_one_operation(db: None, fakes: None) -> None:
    experience_id = await new_experience()
    first = await upload(experience_id, "stub.pdf", b"%PDF-1.4 no")
    await run_ingest(first.id)
    started: list[bool] = []

    async def retry() -> None:
        _, new = await items.upload_item(
            FIXED_PRINCIPAL, experience_id, filename="stub.pdf", data=b"%PDF-1.4 no"
        )
        started.append(new)

    async with anyio.create_task_group() as group:
        group.start_soon(retry)
        group.start_soon(retry)

    assert sorted(started) == [False, True]
    assert await count("operation", item_id=item_id(first)) == 2


async def test_an_operation_stuck_unfinished_can_be_started_again(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    stuck = await upload(experience_id)
    await anyio.sleep(0.05)

    again, started = await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="lease.md",
        data=LEASE,
        limits=IngestLimits(operation_stale_s=0.01),
    )
    await run_ingest(again.id)

    old = await operations.get_operation(FIXED_PRINCIPAL, stuck.id)
    new = await operations.get_operation(FIXED_PRINCIPAL, again.id)
    assert started is True
    assert again.id != stuck.id
    assert isinstance(old.result, OperationError)
    assert (old.metadata.state, old.result.code) == ("FAILED", "INTERRUPTED")
    assert new.metadata.state == "SUCCEEDED"


async def test_another_organization_cannot_touch_an_item_or_its_operation(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    operation = await upload(experience_id)
    other = await second_organization()

    for call in (items.get_item, items.get_profile, items.delete_item):
        with pytest.raises(NotFoundError):
            await call(other, experience_id, item_id(operation))
    with pytest.raises(NotFoundError):
        await items.list_items(other, experience_id, page_size=5, page_token=None)
    with pytest.raises(NotFoundError):
        await items.upload_item(other, experience_id, filename="x.md", data=b"# x")
    with pytest.raises(NotFoundError):
        await operations.get_operation(other, operation.id)
    assert await count("instance_item", id=item_id(operation)) == 1
