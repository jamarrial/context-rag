"""What the application does when its process starts and stops."""

import logging

from anyio import to_thread

from app.db.engine import dispose_engine
from app.services.operations import fail_interrupted_operations
from app.tracing.setup import setup_tracing

logger = logging.getLogger(__name__)


async def startup() -> None:
    """Turn on tracing and close the operations a restart interrupted."""
    await to_thread.run_sync(setup_tracing)
    interrupted = await fail_interrupted_operations()
    if interrupted:
        logger.warning(
            "%d operations were unfinished when the application last stopped. "
            "They are marked failed with the code `interrupted`.",
            interrupted,
        )


async def shutdown() -> None:
    """Close the database connections."""
    await dispose_engine()
