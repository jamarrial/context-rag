import re
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.db.engine import get_engine, session_factory
from app.db.models import (
    EMBEDDING_DIMENSIONS,
    AppUser,
    Experience,
    InstanceChunk,
    InstanceItem,
    Organization,
)
from app.domain.principal import FIXED_ORG_ID, FIXED_USER_ID

pytestmark = pytest.mark.anyio

APP = Path(__file__).resolve().parent.parent / "app"


def vector(*head: float) -> list[float]:
    return [*head, *([0.0] * (EMBEDDING_DIMENSIONS - len(head)))]


def experience(org_id: UUID = FIXED_ORG_ID) -> Experience:
    return Experience(
        org_id=org_id, owner_user_id=FIXED_USER_ID, experience_type="loan"
    )


def item(parent: Experience, content_hash: str = "a" * 64) -> InstanceItem:
    return InstanceItem(
        experience_id=parent.id,
        org_id=parent.org_id,
        title="pay-stub.pdf",
        source_uri=f"blob:{content_hash}",
        content_hash=content_hash,
        media_type="application/pdf",
        size_bytes=10,
    )


def chunk(
    parent: InstanceItem, position: int, body: str, embedding: list[float]
) -> InstanceChunk:
    return InstanceChunk(
        item_id=parent.id,
        experience_id=parent.experience_id,
        org_id=parent.org_id,
        position=position,
        locator={},
        text=body,
        embedded_text=body,
        content_hash="c" * 64,
        embedding=embedding,
        embedding_model="test-model",
        chunker_settings={},
    )


def test_only_the_engine_module_creates_an_engine() -> None:
    creators = [
        str(path.relative_to(APP))
        for path in sorted(APP.rglob("*.py"))
        if re.search(r"\bcreate_(async_)?engine\(", path.read_text())
    ]

    assert creators == ["db/engine.py"]


async def test_the_engine_is_on_the_test_database(db: None) -> None:
    assert get_engine().url.database == "rag_test"


async def test_the_migrations_seed_the_fixed_organization_and_user(db: None) -> None:
    async with session_factory()() as session:
        organization = await session.get(Organization, FIXED_ORG_ID)
        user = await session.get(AppUser, FIXED_USER_ID)

    assert organization is not None
    assert organization.slug == "default"
    assert user is not None
    assert user.org_id == FIXED_ORG_ID


async def test_a_row_cannot_name_an_organization_that_does_not_exist(db: None) -> None:
    async with session_factory()() as session:
        session.add(experience(org_id=uuid4()))
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_an_experience_holds_one_item_per_content_hash(db: None) -> None:
    async with session_factory()() as session:
        parent = experience()
        session.add(parent)
        await session.flush()
        session.add(item(parent))
        await session.flush()
        session.add(item(parent))
        with pytest.raises(IntegrityError):
            await session.flush()


async def test_chunks_order_by_cosine_distance_and_match_full_text(db: None) -> None:
    async with session_factory()() as session:
        parent = experience()
        session.add(parent)
        await session.flush()
        document = item(parent)
        session.add(document)
        await session.flush()
        session.add_all(
            [
                chunk(document, 0, "Pay stub issued on 3 October", vector(1.0, 0.0)),
                chunk(document, 1, "The applicant lives in Ohio", vector(0.0, 1.0)),
            ]
        )
        await session.commit()

        nearest = await session.scalars(
            select(InstanceChunk.position).order_by(
                InstanceChunk.embedding.cosine_distance(vector(0.1, 0.9))
            )
        )
        matching = await session.scalars(
            select(InstanceChunk.position).where(
                InstanceChunk.text_search.op("@@")(
                    func.plainto_tsquery("english", "applicant")
                )
            )
        )

    assert list(nearest) == [1, 0]
    assert list(matching) == [1]


async def test_deleting_an_experience_removes_its_items_and_chunks(db: None) -> None:
    async with session_factory()() as session:
        parent = experience()
        session.add(parent)
        await session.flush()
        document = item(parent)
        session.add(document)
        await session.flush()
        session.add(chunk(document, 0, "Pay stub", vector(1.0)))
        await session.commit()

        await session.delete(parent)
        await session.commit()
        items = await session.scalar(select(func.count()).select_from(InstanceItem))
        chunks = await session.scalar(select(func.count()).select_from(InstanceChunk))

    assert (items, chunks) == (0, 0)


async def test_every_table_but_organization_has_org_id(db: None) -> None:
    async with get_engine().connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT t.table_name FROM information_schema.tables t "
                "WHERE t.table_schema = 'public' AND t.table_name NOT IN "
                "('organization', 'alembic_version') AND NOT EXISTS ("
                "SELECT 1 FROM information_schema.columns c "
                "WHERE c.table_name = t.table_name AND c.column_name = 'org_id')"
            )
        )

    assert rows.scalars().all() == []


async def test_an_item_holds_one_chunk_per_position(db: None) -> None:
    async with session_factory()() as session:
        parent = experience()
        session.add(parent)
        await session.flush()
        document = item(parent)
        session.add(document)
        await session.flush()
        session.add(chunk(document, 0, "Pay stub", vector(1.0)))
        await session.flush()
        session.add(chunk(document, 0, "Pay stub again", vector(1.0)))
        with pytest.raises(IntegrityError):
            await session.flush()
