from datetime import date
from uuid import UUID, uuid4

import pytest

from app.db.blobs import blob_store, content_hash
from app.domain.errors import (
    NotFoundError,
    RefusedError,
    TooLargeError,
    UnsupportedTypeError,
)
from app.domain.experience import ExperienceCreate
from app.domain.limits import IngestLimits
from app.domain.principal import FIXED_PRINCIPAL
from app.services import experiences, items
from app.services.ingest import PARSE_SUFFIX, run_ingest
from tests.fakes import FakeEmbedder, FakeProfiler, count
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
