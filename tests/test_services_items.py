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
from app.domain.limits import IngestLimits
from app.domain.principal import FIXED_PRINCIPAL
from app.services import experiences, items, operations
from app.services.ingest import PARSE_SUFFIX, run_ingest
from tests.fakes import FakeEmbedder, FakeProfiler, count, second_organization
from tests.fixtures import samples

pytestmark = pytest.mark.anyio

LEASE = samples.MARKDOWN.encode()


async def new_experience() -> UUID:
    created = await experiences.create_experience(
        FIXED_PRINCIPAL, ExperienceCreate(experience_type="loan_application")
    )
    return created.id


async def test_an_upload_becomes_a_pending_item_with_an_operation_to_start(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()

    upload, start = await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="uploads/lease.md",
        data=LEASE,
        item_date=date(2026, 1, 1),
    )

    assert start is True
    assert upload.item.status == "pending"
    assert upload.item.title == "lease.md"
    assert upload.item.media_type == "text/markdown"
    assert upload.item.size_bytes == len(LEASE)
    assert upload.item.content_hash == content_hash(LEASE)
    assert upload.item.item_date == date(2026, 1, 1)
    assert upload.operation.status == "pending"
    assert upload.operation.item_id == upload.item.id
    assert blob_store().read(upload.item.content_hash) == LEASE


async def test_the_same_bytes_twice_give_one_item_one_operation_one_model_call(
    db: None, fakes: None, profiler: FakeProfiler
) -> None:
    experience_id = await new_experience()
    first, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    await run_ingest(first.operation.id)

    second, start = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="renamed.md", data=LEASE
    )

    assert start is False
    assert second.item.id == first.item.id
    assert second.operation.id == first.operation.id
    assert second.operation.status == "succeeded"
    assert await count("instance_item", experience_id=experience_id) == 1
    assert await count("operation", item_id=first.item.id) == 1
    assert len(profiler.texts) == 1


async def test_the_same_bytes_while_the_first_upload_is_pending_start_nothing(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    first, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )

    second, start = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )

    assert start is False
    assert second.operation.id == first.operation.id


async def test_a_failed_ingest_runs_again_on_the_same_item_when_uploaded_again(
    db: None, fakes: None, embedder: FakeEmbedder
) -> None:
    experience_id = await new_experience()
    first, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    embedder.fail_documents = True
    await run_ingest(first.operation.id)
    embedder.fail_documents = False

    second, start = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    await run_ingest(second.operation.id)

    detail = await items.get_item(FIXED_PRINCIPAL, experience_id, first.item.id)
    assert start is True
    assert second.item.id == first.item.id
    assert second.operation.id != first.operation.id
    assert second.item.status == "pending"
    assert detail.status == "ready"
    assert await count("operation", item_id=first.item.id) == 2
    assert await count("instance_chunk", item_id=first.item.id) == 3


@pytest.mark.parametrize(
    ("filename", "data", "error", "code"),
    [
        ("sheet.xlsx", b"PK", UnsupportedTypeError, "unsupported_type"),
        ("lease.md", b"x" * 101, TooLargeError, "too_large"),
        ("lease.md", b"", RefusedError, "empty_file"),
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


async def test_an_upload_needs_an_experience_that_exists_and_is_not_deleted(
    db: None, fakes: None
) -> None:
    deleted = await new_experience()
    await experiences.delete_experience(FIXED_PRINCIPAL, deleted)

    for experience_id in (uuid4(), deleted):
        with pytest.raises(NotFoundError) as raised:
            await items.upload_item(
                FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
            )
        assert raised.value.code == "experience_not_found"
    with pytest.raises(NotFoundError):
        await items.list_items(FIXED_PRINCIPAL, deleted, page_size=5, page_token=None)


async def test_an_item_is_read_with_its_profile_once_it_is_ready(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    upload, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    before = await items.get_item(FIXED_PRINCIPAL, experience_id, upload.item.id)

    await run_ingest(upload.operation.id)
    after = await items.get_item(FIXED_PRINCIPAL, experience_id, upload.item.id)

    assert before.profile is None
    assert after.status == "ready"
    assert after.profile is not None
    assert after.profile.title == "Lease Agreement"
    assert after.profile.profiled_by == "fake:profiler"
    with pytest.raises(NotFoundError) as raised:
        await items.get_item(FIXED_PRINCIPAL, experience_id, uuid4())
    assert raised.value.code == "item_not_found"


async def test_items_are_paged_newest_first(db: None, fakes: None) -> None:
    experience_id = await new_experience()
    uploaded = [
        (
            await items.upload_item(
                FIXED_PRINCIPAL,
                experience_id,
                filename=f"note-{number}.txt",
                data=f"Note number {number}".encode(),
            )
        )[0].item.id
        for number in range(3)
    ]

    first = await items.list_items(
        FIXED_PRINCIPAL, experience_id, page_size=2, page_token=None
    )
    second = await items.list_items(
        FIXED_PRINCIPAL, experience_id, page_size=2, page_token=first.next_page_token
    )

    assert [item.id for item in [*first.items, *second.items]] == uploaded[::-1]
    assert second.next_page_token is None


async def test_a_shared_file_is_deleted_with_the_last_item_that_holds_it(
    db: None, fakes: None
) -> None:
    one, two = await new_experience(), await new_experience()
    first, _ = await items.upload_item(
        FIXED_PRINCIPAL, one, filename="lease.md", data=LEASE
    )
    second, _ = await items.upload_item(
        FIXED_PRINCIPAL, two, filename="lease.md", data=LEASE
    )
    await run_ingest(first.operation.id)
    await run_ingest(second.operation.id)
    digest = first.item.content_hash
    store = blob_store()

    await items.delete_item(FIXED_PRINCIPAL, one, first.item.id)
    kept = (store.exists(digest), store.exists(digest, PARSE_SUFFIX))
    await items.delete_item(FIXED_PRINCIPAL, two, second.item.id)

    assert kept == (True, True)
    assert (store.exists(digest), store.exists(digest, PARSE_SUFFIX)) == (False, False)
    assert await count("instance_item") == 0
    assert await count("instance_chunk") == 0
    assert await count("operation") == 0
    with pytest.raises(NotFoundError):
        await items.delete_item(FIXED_PRINCIPAL, two, second.item.id)


async def test_a_retry_takes_the_name_and_the_date_of_the_new_upload(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    wrong, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.pdf", data=LEASE
    )
    await run_ingest(wrong.operation.id)
    failed = await operations.get_operation(FIXED_PRINCIPAL, wrong.operation.id)

    right, started = await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="lease.md",
        data=LEASE,
        item_date=date(2026, 1, 1),
    )
    await run_ingest(right.operation.id)

    detail = await items.get_item(FIXED_PRINCIPAL, experience_id, wrong.item.id)
    assert failed.error is not None
    assert failed.error.code == "unreadable"
    assert started is True
    assert right.item.id == wrong.item.id
    assert (detail.title, detail.media_type) == ("lease.md", "text/markdown")
    assert detail.item_date == date(2026, 1, 1)
    assert detail.status == "ready"


async def test_a_very_long_name_keeps_its_extension(db: None, fakes: None) -> None:
    experience_id = await new_experience()

    upload, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename=f"{'n' * 600}.md", data=LEASE
    )
    await run_ingest(upload.operation.id)

    detail = await items.get_item(FIXED_PRINCIPAL, experience_id, upload.item.id)
    assert len(detail.title) == 500
    assert detail.title.endswith(".md")
    assert detail.status == "ready"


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

    assert scheduled == [first.operation.id]


async def test_two_retries_at_once_start_one_operation(db: None, fakes: None) -> None:
    experience_id = await new_experience()
    first, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="stub.pdf", data=b"%PDF-1.4 no"
    )
    await run_ingest(first.operation.id)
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
    assert await count("operation", item_id=first.item.id) == 2


async def test_an_operation_stuck_unfinished_can_be_started_again(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    stuck, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    await anyio.sleep(0.05)

    again, started = await items.upload_item(
        FIXED_PRINCIPAL,
        experience_id,
        filename="lease.md",
        data=LEASE,
        limits=IngestLimits(operation_stale_s=0.01),
    )
    await run_ingest(again.operation.id)

    old = await operations.get_operation(FIXED_PRINCIPAL, stuck.operation.id)
    new = await operations.get_operation(FIXED_PRINCIPAL, again.operation.id)
    assert started is True
    assert again.operation.id != stuck.operation.id
    assert old.error is not None
    assert (old.status, old.error.code) == ("failed", "interrupted")
    assert new.status == "succeeded"


async def test_another_organization_cannot_touch_an_item_or_its_operation(
    db: None, fakes: None
) -> None:
    experience_id = await new_experience()
    upload, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    other = await second_organization()

    with pytest.raises(NotFoundError):
        await items.get_item(other, experience_id, upload.item.id)
    with pytest.raises(NotFoundError):
        await items.list_items(other, experience_id, page_size=5, page_token=None)
    with pytest.raises(NotFoundError):
        await items.delete_item(other, experience_id, upload.item.id)
    with pytest.raises(NotFoundError):
        await items.upload_item(other, experience_id, filename="x.md", data=b"# x")
    with pytest.raises(NotFoundError):
        await operations.get_operation(other, upload.operation.id)
    assert await count("instance_item", id=upload.item.id) == 1


async def test_a_profile_in_an_older_shape_is_left_out(db: None, fakes: None) -> None:
    experience_id = await new_experience()
    upload, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience_id, filename="lease.md", data=LEASE
    )
    await run_ingest(upload.operation.id)
    async with get_engine().begin() as connection:
        await connection.execute(
            text("UPDATE instance_item SET profile_schema_version = 0 WHERE id = :id"),
            {"id": upload.item.id},
        )

    detail = await items.get_item(FIXED_PRINCIPAL, experience_id, upload.item.id)

    assert detail.status == "ready"
    assert detail.profile is None
