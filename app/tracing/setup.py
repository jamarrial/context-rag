"""Send traces of model calls to the MLflow server."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import mlflow
from mlflow.entities import LiveSpan

from app.settings import get_settings

EXPERIMENT = "context-rag"
logger = logging.getLogger(__name__)
_enabled = False


def setup_tracing() -> bool:
    """Point MLflow at the tracking server and trace every Pydantic AI call.

    Call it once when the application starts. It blocks on one request to the
    server, so call it from a worker thread.

    Returns:
        True when tracing is on. False when the server cannot be reached: the
        application then runs without traces, and a warning says so.
    """
    global _enabled
    try:
        mlflow.set_tracking_uri(get_settings().mlflow_tracking_uri)
        mlflow.set_experiment(EXPERIMENT)
        mlflow.pydantic_ai.autolog()
    except Exception:
        logger.warning(
            "The MLflow server cannot be reached, so model calls are not traced. "
            "Start it with `uv run poe mlflow`.",
            exc_info=True,
        )
        _enabled = False
        return False
    _enabled = True
    return True


class Span:
    """What a traced block records. Does nothing when tracing is off."""

    def __init__(self, live: LiveSpan | None = None) -> None:
        """Wrap an MLflow span, or nothing."""
        self._live = live

    def set_inputs(self, inputs: dict[str, Any]) -> None:
        """Record what went into the block."""
        if self._live is not None:
            self._live.set_inputs(inputs)

    def set_outputs(self, outputs: dict[str, Any]) -> None:
        """Record what came out of the block."""
        if self._live is not None:
            self._live.set_outputs(outputs)


@contextmanager
def span(name: str) -> Iterator[Span]:
    """Open a span around a block when tracing is on.

    Args:
        name: The span's name in the trace.
    """
    if not _enabled:
        yield Span()
        return
    with mlflow.start_span(name=name) as live:
        yield Span(live)
