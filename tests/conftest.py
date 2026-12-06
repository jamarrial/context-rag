"""Fixtures shared by every test.

The application's one engine is pointed at the database ``rag_test`` when this
file is imported, before any test can import the application. No test can
reach the development database through it.
"""

import atexit
import shutil
import tempfile
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.db import blobs
from app.db import engine as db_engine
from app.domain.principal import FIXED_ORG_ID, FIXED_USER_ID
from app.services import runtime as service_runtime
from ops._shared import MAINTENANCE_DATABASE, ROOT, connect, parse_database_url
from tests.fakes import FakeEmbedder, FakeProfiler, fake_runtime

TEST_DATABASE = "rag_test"
# Used when .env is absent: a host that cannot resolve, so nothing connects.
UNREACHABLE_URL = f"postgresql+psycopg://nobody@unconfigured.invalid/{TEST_DATABASE}"


def _test_url() -> str | None:
    """Return the settings' database URL with only the database name replaced."""
    try:
        from app.settings import get_settings

        url = get_settings().database_url
    except ValidationError:
        return None
    return (
        make_url(url).set(database=TEST_DATABASE).render_as_string(hide_password=False)
    )


TEST_URL = _test_url()
# One connection per session: each test runs in its own event loop.
db_engine.configure(TEST_URL or UNREACHABLE_URL, pooled=False)
# Uploaded files go to a folder of this test run, never to the project's own.
TEST_BLOBS = Path(tempfile.mkdtemp(prefix="rag-test-blobs-"))
blobs.configure(TEST_BLOBS)
# The folder is removed when the test run ends.
atexit.register(shutil.rmtree, TEST_BLOBS, ignore_errors=True)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def migrated_database() -> str:
    """Drop and create ``rag_test``, then apply every migration to it."""
    if TEST_URL is None:
        pytest.fail(".env is missing or incomplete. Run `uv run poe env`.")
    address = parse_database_url(TEST_URL)
    with connect(address, database=MAINTENANCE_DATABASE) as connection:
        connection.execute(f'DROP DATABASE IF EXISTS "{TEST_DATABASE}" WITH (FORCE)')
        connection.execute(f'CREATE DATABASE "{TEST_DATABASE}"')
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = TEST_URL
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
    return TEST_URL


@pytest.fixture
async def db(migrated_database: str) -> AsyncIterator[None]:
    """Give a test the migrated ``rag_test`` database, and empty it afterwards.

    Stops the whole run if the application's engine is on any other database.
    """
    engine = db_engine.get_engine()
    async with engine.connect() as connection:
        name = await connection.scalar(text("SELECT current_database()"))
    if name != TEST_DATABASE:
        pytest.exit(f"The engine is on `{name}`, not `{TEST_DATABASE}`.", returncode=3)
    yield
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE experience, operation CASCADE"))
        await connection.execute(
            text("DELETE FROM app_user WHERE id <> :id"), {"id": FIXED_USER_ID}
        )
        await connection.execute(
            text("DELETE FROM organization WHERE id <> :id"), {"id": FIXED_ORG_ID}
        )


@pytest.fixture
def profiler() -> FakeProfiler:
    return FakeProfiler()


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def fakes(profiler: FakeProfiler, embedder: FakeEmbedder) -> Iterator[None]:
    """Run the services with fake models. No model is loaded and none is called."""
    service_runtime.set_runtime(fake_runtime(embedder=embedder, profiler=profiler))
    yield
    service_runtime.set_runtime(None)


@pytest.fixture
async def client(db: None, fakes: None) -> AsyncIterator[AsyncClient]:
    """Call the application in-process, on the test database and fake models."""
    from main import app

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http:
        yield http
