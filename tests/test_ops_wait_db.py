from collections.abc import Callable

import psycopg
import pytest

from ops import wait_db
from ops._shared import DatabaseAddress, SetupError, parse_database_url

ADDRESS = parse_database_url("postgresql+psycopg://postgres:secret@127.0.0.1:5432/rag")


class FakeClock:
    """A clock that only moves when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def failing_then_ok(failures: int) -> Callable[[DatabaseAddress], None]:
    remaining = [failures]

    def try_once(_: DatabaseAddress) -> None:
        if remaining[0] > 0:
            remaining[0] -= 1
            raise psycopg.OperationalError(
                "connection failed: the database system is starting up"
            )

    return try_once


def test_returns_at_once_when_the_database_is_up() -> None:
    clock = FakeClock()

    failures = wait_db.wait_for_database(
        ADDRESS, try_once=failing_then_ok(0), sleep=clock.sleep, clock=clock
    )

    assert failures == 0
    assert clock.now == 0.0


def test_retries_until_the_database_accepts_connections() -> None:
    clock = FakeClock()

    failures = wait_db.wait_for_database(
        ADDRESS, try_once=failing_then_ok(3), sleep=clock.sleep, clock=clock
    )

    assert failures == 3
    assert clock.now == 3.0


def test_stops_with_the_reset_instruction_when_time_runs_out() -> None:
    clock = FakeClock()

    with pytest.raises(SetupError, match="did not accept connections") as raised:
        wait_db.wait_for_database(
            ADDRESS,
            timeout_s=5,
            try_once=failing_then_ok(1000),
            sleep=clock.sleep,
            clock=clock,
        )

    assert "starting up" in str(raised.value)
    assert clock.now == 5.0


def test_rejected_password_stops_at_once_and_names_the_fix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = FakeClock()
    monkeypatch.setattr(wait_db, "password_rejected", lambda error: True)

    with pytest.raises(SetupError, match="reset --data") as raised:
        wait_db.wait_for_database(
            ADDRESS, try_once=failing_then_ok(1000), sleep=clock.sleep, clock=clock
        )

    assert "bootstrap" in str(raised.value)
    assert clock.now == 0.0


def test_parse_database_url_reads_both_drivers_and_hides_the_password() -> None:
    mlflow = parse_database_url("postgresql://postgres:s3cr3t@127.0.0.1:5432/mlflow")

    assert (ADDRESS.host, ADDRESS.port, ADDRESS.user, ADDRESS.database) == (
        "127.0.0.1",
        5432,
        "postgres",
        "rag",
    )
    assert mlflow.database == "mlflow"
    assert mlflow.password.get_secret_value() == "s3cr3t"
    assert "s3cr3t" not in repr(mlflow)
    assert "s3cr3t" not in mlflow.model_dump_json()


def test_parse_database_url_stops_on_an_incomplete_url() -> None:
    with pytest.raises(SetupError, match="incomplete"):
        parse_database_url("postgresql+psycopg://127.0.0.1:5432/rag")
