from dataclasses import dataclass, field
from types import TracebackType
from typing import Self

import psycopg
import pytest

from ops._shared import (
    MAINTENANCE_DATABASE,
    DatabaseAddress,
    SetupError,
    parse_database_url,
)
from ops.ensure_db import ensure_database

ADDRESS = parse_database_url("postgresql://postgres:secret@127.0.0.1:5432/mlflow")


@dataclass
class FakeCursor:
    row: tuple[int] | None

    def fetchone(self) -> tuple[int] | None:
        return self.row


@dataclass
class FakeConnection:
    """Answers the existence query, then fails or accepts the CREATE statement."""

    exists: bool
    create_error: Exception | None = None
    statements: list[str] = field(default_factory=list)
    closed: bool = False

    def execute(self, query: object, params: object = None) -> FakeCursor:
        text = query if isinstance(query, str) else query.as_string(None)  # type: ignore[attr-defined]
        self.statements.append(text)
        if text.startswith("CREATE DATABASE") and self.create_error:
            raise self.create_error
        return FakeCursor((1,) if self.exists else None)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.closed = True


def opener(connection: FakeConnection, seen: list[str]):  # type: ignore[no-untyped-def]
    def open_connection(address: DatabaseAddress, *, database: str) -> FakeConnection:
        seen.append(database)
        return connection

    return open_connection


def test_does_nothing_when_the_database_exists() -> None:
    connection = FakeConnection(exists=True)
    seen: list[str] = []

    created = ensure_database(ADDRESS, open_connection=opener(connection, seen))

    assert created is False
    assert seen == [MAINTENANCE_DATABASE]
    assert len(connection.statements) == 1
    assert connection.closed is True


def test_creates_the_database_with_a_quoted_name() -> None:
    connection = FakeConnection(exists=False)

    created = ensure_database(ADDRESS, open_connection=opener(connection, []))

    assert created is True
    assert connection.statements[-1] == 'CREATE DATABASE "mlflow"'
    assert connection.closed is True


def test_a_concurrent_create_counts_as_already_there() -> None:
    connection = FakeConnection(
        exists=False, create_error=psycopg.errors.DuplicateDatabase("already exists")
    )

    assert ensure_database(ADDRESS, open_connection=opener(connection, [])) is False


def test_a_refused_create_is_reported_as_such_not_as_unreachable() -> None:
    connection = FakeConnection(
        exists=False, create_error=psycopg.errors.InsufficientPrivilege("denied")
    )

    with pytest.raises(SetupError, match="would not create") as raised:
        ensure_database(ADDRESS, open_connection=opener(connection, []))

    assert "poe up" not in str(raised.value)


def test_unreachable_server_points_to_up() -> None:
    def refuse(address: DatabaseAddress, *, database: str) -> FakeConnection:
        raise psycopg.OperationalError("connection refused")

    with pytest.raises(SetupError, match="uv run poe up"):
        ensure_database(ADDRESS, open_connection=refuse)


def test_rejected_password_names_the_variable() -> None:
    def reject(address: DatabaseAddress, *, database: str) -> FakeConnection:
        raise psycopg.OperationalError(
            "password authentication failed",
            pgconn=psycopg.errors.FinishedPGconn(used_password=True),
        )

    with pytest.raises(SetupError, match="MLFLOW_BACKEND_STORE_URI") as raised:
        ensure_database(ADDRESS, open_connection=reject)

    assert "secret" not in str(raised.value)
