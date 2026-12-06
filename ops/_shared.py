"""Helpers shared by the setup scripts. This module is not a script.

It must stay importable before ``.env`` exists, so it never imports
``app.settings`` at module level.
"""

import subprocess
import sys
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg
from pydantic import BaseModel, SecretStr, ValidationError
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

if TYPE_CHECKING:
    from app.llm.catalog import RetrievalModels
    from app.settings import Settings

ROOT = Path(__file__).resolve().parent.parent
MAINTENANCE_DATABASE = "postgres"
# The Hugging Face repositories Docling loads to read a PDF: page layout, tables.
DOCLING_LAYOUT_REPO = "docling-project/docling-layout-heron"
DOCLING_TABLE_REPO = "docling-project/docling-models"
INTERRUPTED = 130


class SetupError(Exception):
    """A setup step cannot proceed. The message names the one thing to fix."""


class DatabaseAddress(BaseModel):
    """Where a PostgreSQL database lives, parsed from a SQLAlchemy URL."""

    host: str
    port: int
    user: str
    password: SecretStr
    database: str


def parse_database_url(url: str) -> DatabaseAddress:
    """Parse a URL such as ``postgresql+psycopg://user:pw@host:5432/name``.

    Raises:
        SetupError: The value is not a complete PostgreSQL URL. The message
            never repeats any part of the URL.
    """
    try:
        parsed = make_url(url)
    except (ArgumentError, ValueError):
        # `from None`: the original error must not carry the URL into a traceback.
        raise SetupError(
            "A database URL in .env cannot be read. Compare .env with .env.example."
        ) from None
    if parsed.get_backend_name() != "postgresql":
        raise SetupError(
            "A database URL in .env is not a PostgreSQL URL. Compare .env with "
            ".env.example."
        )
    if not (parsed.host and parsed.username and parsed.password and parsed.database):
        raise SetupError(
            "A database URL in .env is incomplete. It needs a user, a password, "
            "a host and a database name. Compare .env with .env.example."
        )
    if "@" in parsed.host:
        # An unescaped @ in the password shifts its tail into the host.
        raise SetupError(
            "The password in a database URL in .env contains a character that must "
            "be percent-encoded, such as @."
        )
    return DatabaseAddress(
        host=parsed.host,
        port=parsed.port or 5432,
        user=parsed.username,
        password=SecretStr(str(parsed.password)),
        database=parsed.database,
    )


def connect(
    address: DatabaseAddress, *, database: str, timeout_s: int = 5
) -> psycopg.Connection[tuple[object, ...]]:
    """Open an autocommit connection to ``database`` on the server at ``address``.

    ``timeout_s`` bounds one connection attempt. psycopg treats values below 2 as 2.
    """
    return psycopg.connect(
        host=address.host,
        port=address.port,
        user=address.user,
        password=address.password.get_secret_value(),
        dbname=database,
        connect_timeout=timeout_s,
        autocommit=True,
    )


def password_rejected(error: psycopg.OperationalError) -> bool:
    """Say whether a failed connection got as far as exchanging a password.

    A connection-time error carries no SQLSTATE, so the closed connection's
    flags are the reliable signal. Both are false while the server is still
    starting, which is the case worth retrying.
    """
    connection = error.pgconn
    return connection is not None and (
        connection.used_password or connection.needs_password
    )


def load_settings() -> "Settings":
    """Return the application settings, which need ``.env`` to exist.

    Raises:
        SetupError: ``.env`` is missing or lacks a required variable.
    """
    try:
        from app.settings import settings
    except ValidationError:
        # `from None`: a validation error can show part of an input value.
        raise SetupError(
            ".env is missing or incomplete. Run `uv run poe env`, then compare .env "
            "with .env.example."
        ) from None
    return settings


def load_retrieval_models() -> "RetrievalModels":
    """Return the retrieval model names from the model catalog.

    Raises:
        SetupError: The catalog file is missing or invalid.
    """
    from app.llm.catalog import CATALOG_FILE, load_catalog

    try:
        return load_catalog().retrieval
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise SetupError(
            f"{CATALOG_FILE.name} is missing or invalid ({type(error).__name__}). "
            "It needs a [retrieval] table with `embedder`, `reranker` and "
            "`max_chunk_tokens`."
        ) from error


def report(message: str) -> None:
    """Print one progress line."""
    print(message, flush=True)


def stop(message: str) -> None:
    """Print the line that says why a step stopped."""
    print(f"STOPPED  {message}", file=sys.stderr, flush=True)


def run_command(
    args: Sequence[str], *, timeout_s: float
) -> subprocess.CompletedProcess[str]:
    """Run a command from the repo root and capture its output.

    The command gets no standard input, so one that prompts fails at once
    instead of waiting unseen for the timeout.

    Raises:
        SetupError: The command is not installed or does not finish in time.
    """
    try:
        return subprocess.run(
            args,
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except FileNotFoundError as error:
        raise SetupError(f"`{args[0]}` is not installed or not on the PATH.") from error
    except subprocess.TimeoutExpired as error:
        raise SetupError(
            f"`{' '.join(args)}` did not finish within {timeout_s:.0f} seconds."
        ) from error


def run_step(step: Callable[[], None]) -> int:
    """Run one setup step and turn its outcome into an exit code.

    A ``SetupError`` becomes exit code 1 and one line on standard error. An
    interrupt becomes the conventional exit code 130, with no traceback.
    """
    try:
        step()
    except SetupError as error:
        stop(str(error))
        return 1
    except KeyboardInterrupt:
        stop("interrupted")
        return INTERRUPTED
    return 0
