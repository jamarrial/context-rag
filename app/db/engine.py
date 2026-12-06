"""The application's one database engine and its session factory.

Every session in the application comes from ``session_factory``. Nothing is
connected until the first session is used.
"""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.settings import get_settings

_url: str | None = None
_pooled: bool = True
_engine: AsyncEngine | None = None
_factory: async_sessionmaker[AsyncSession] | None = None


def configure(url: str, *, pooled: bool = True) -> None:
    """Point the engine at ``url`` in place of the one in the settings.

    Call it before the first session is used.

    Args:
        url: A SQLAlchemy URL for the ``postgresql+psycopg`` driver.
        pooled: False opens a new connection for each session, which lets
            sessions be used from more than one event loop.

    Raises:
        RuntimeError: The engine already exists.
    """
    global _url, _pooled
    if _engine is not None:
        raise RuntimeError("The engine already exists. Configure it before first use.")
    _url = url
    _pooled = pooled


def get_engine() -> AsyncEngine:
    """Return the engine, creating it on first use."""
    global _engine
    if _engine is None:
        url = _url if _url is not None else get_settings().database_url
        _engine = (
            create_async_engine(url)
            if _pooled
            else create_async_engine(url, poolclass=NullPool)
        )
    return _engine


def session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the factory every session comes from.

    Objects stay readable after a commit, so a service can return what it wrote.
    """
    global _factory
    if _factory is None:
        _factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _factory


async def dispose_engine() -> None:
    """Close every pooled connection. The next use creates a new engine."""
    global _engine, _factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _factory = None
