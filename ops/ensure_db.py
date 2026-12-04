"""Create the MLflow database if it does not exist.

MLflow keeps its own ``alembic_version`` table, so it gets its own database in
the same PostgreSQL server. MLflow creates its tables itself on first start.
Run as part of ``uv run poe up``.
"""

from collections.abc import Callable

import psycopg
from psycopg import sql

from ops._shared import (
    MAINTENANCE_DATABASE,
    DatabaseAddress,
    SetupError,
    connect,
    load_settings,
    parse_database_url,
    password_rejected,
    report,
    run_step,
)


def ensure_database(
    address: DatabaseAddress,
    *,
    open_connection: Callable[..., psycopg.Connection[tuple[object, ...]]] = connect,
) -> bool:
    """Create ``address.database`` on its server unless it already exists.

    Returns:
        True when the database was created, False when it was already there.

    Raises:
        SetupError: The server cannot be reached, rejects the password, or
            refuses to create the database.
    """
    try:
        connection = open_connection(address, database=MAINTENANCE_DATABASE)
    except psycopg.OperationalError as error:
        if password_rejected(error):
            raise SetupError(
                "PostgreSQL rejected the password in MLFLOW_BACKEND_STORE_URI. It "
                "must be the password that DATABASE_URL uses. Compare .env with "
                ".env.example."
            ) from error
        raise SetupError(
            f"Could not connect to PostgreSQL at {address.host}:{address.port} to "
            f"create the `{address.database}` database. Run `uv run poe up` first."
        ) from error

    with connection:
        try:
            exists = connection.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (address.database,)
            ).fetchone()
            if exists:
                return False
            # CREATE DATABASE cannot run in a transaction or take a bound
            # parameter, so the name is composed as a quoted identifier.
            connection.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(address.database))
            )
        except psycopg.errors.DuplicateDatabase:
            # Another run created it between the check and the statement.
            return False
        except psycopg.Error as error:
            reason = error.diag.message_primary or type(error).__name__
            raise SetupError(
                f"PostgreSQL would not create the `{address.database}` database: "
                f"{reason}"
            ) from error
    return True


def _step() -> None:
    settings = load_settings()
    if not settings.mlflow_backend_store_uri:
        raise SetupError(
            "MLFLOW_BACKEND_STORE_URI is not set. Copy its line from .env.example "
            "into .env and replace the placeholder with the database password."
        )
    address = parse_database_url(settings.mlflow_backend_store_uri)
    created = ensure_database(address)
    report(f"{'created ' if created else 'ok      '} database `{address.database}`")


def main() -> int:
    """Entry point for ``python -m ops.ensure_db``."""
    return run_step(_step)


if __name__ == "__main__":
    raise SystemExit(main())
