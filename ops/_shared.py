"""Helpers shared by the setup scripts. This module is not a script.

It must stay importable before ``.env`` exists, so it never imports
``app.settings``.
"""

import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg
from pydantic import BaseModel, SecretStr, ValidationError
from sqlalchemy.engine import make_url

if TYPE_CHECKING:
    from app.settings import Settings

ROOT = Path(__file__).resolve().parent.parent
MAINTENANCE_DATABASE = "postgres"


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
    """Parse a SQLAlchemy URL such as ``postgresql+psycopg://user:pw@host:5432/name``.

    Raises:
        SetupError: The URL lacks a host, user, password or database name.
    """
    parsed = make_url(url)
    if not (parsed.host and parsed.username and parsed.password and parsed.database):
        raise SetupError(
            "A database URL in .env is incomplete. It needs a user, a password, "
            "a host and a database name. Compare .env with .env.example."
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
    except ValidationError as error:
        raise SetupError(
            ".env is missing or incomplete. Run `uv run poe env`, then compare .env "
            "with .env.example."
        ) from error
    return settings


def report(message: str) -> None:
    """Print one progress line."""
    print(message, flush=True)


def run_command(
    args: Sequence[str], *, timeout_s: float
) -> subprocess.CompletedProcess[str]:
    """Run a command from the repo root and capture its output.

    Raises:
        SetupError: The command is not installed or does not finish in time.
    """
    try:
        return subprocess.run(
            args,
            cwd=ROOT,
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
    """Run one setup step and turn a ``SetupError`` into an exit code and a message."""
    try:
        step()
    except SetupError as error:
        print(f"STOPPED  {error}", file=sys.stderr, flush=True)
        return 1
    return 0
