"""Create the MLflow database if it does not exist.

MLflow keeps its own ``alembic_version`` table, so it gets its own database in
the same PostgreSQL server. MLflow creates its tables itself on first start.
Run as part of ``uv run poe up``.
"""

import psycopg
from psycopg import sql

from ops._shared import (
    MAINTENANCE_DATABASE,
    DatabaseAddress,
    SetupError,
    connect,
    load_settings,
    parse_database_url,
    report,
    run_step,
)


def ensure_database(address: DatabaseAddress) -> bool:
    """Create ``address.database`` on its server unless it already exists.

    Returns:
        True when the database was created, False when it was already there.

    Raises:
        SetupError: The server cannot be reached.
    """
    try:
        with connect(address, database=MAINTENANCE_DATABASE) as connection:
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
            return True
    except psycopg.OperationalError as error:
        raise SetupError(
            f"Could not connect to PostgreSQL at {address.host}:{address.port} to create "
            f"the `{address.database}` database. Run `uv run poe up` first."
        ) from error


def _step() -> None:
    settings = load_settings()
    if not settings.mlflow_backend_store_uri:
        raise SetupError(
            "MLFLOW_BACKEND_STORE_URI is not set. Copy its line from .env.example into .env."
        )
    address = parse_database_url(settings.mlflow_backend_store_uri)
    created = ensure_database(address)
    report(f"{'created ' if created else 'ok      '} database `{address.database}`")


def main() -> int:
    """Entry point for ``python -m ops.ensure_db``."""
    return run_step(_step)


if __name__ == "__main__":
    raise SystemExit(main())
