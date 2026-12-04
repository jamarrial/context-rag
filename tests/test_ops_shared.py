import subprocess

import psycopg
import pytest

from ops import _shared
from ops._shared import (
    INTERRUPTED,
    SetupError,
    parse_database_url,
    password_rejected,
    run_command,
    run_step,
)


def connection_error(**flags: bool) -> psycopg.OperationalError:
    return psycopg.OperationalError(
        "connection failed", pgconn=psycopg.errors.FinishedPGconn(**flags)
    )


def test_password_is_rejected_when_one_was_exchanged() -> None:
    assert password_rejected(connection_error(used_password=True)) is True


def test_password_is_rejected_when_one_was_required_and_absent() -> None:
    assert password_rejected(connection_error(needs_password=True)) is True


def test_server_still_starting_is_not_a_rejected_password() -> None:
    assert password_rejected(connection_error()) is False


def test_timeout_without_a_connection_is_not_a_rejected_password() -> None:
    assert password_rejected(psycopg.errors.ConnectionTimeout("timed out")) is False


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not a url",
        "postgresql://postgres:pw@127.0.0.1:notaport/rag",
    ],
)
def test_unreadable_url_stops_without_echoing_it(url: str) -> None:
    with pytest.raises(SetupError) as raised:
        parse_database_url(url)

    assert raised.value.__cause__ is None
    assert "notaport" not in str(raised.value)


def test_unescaped_at_sign_in_the_password_is_named_not_leaked() -> None:
    with pytest.raises(SetupError, match="percent-encoded") as raised:
        parse_database_url("postgresql://postgres:hunter2@tail@127.0.0.1:5432/rag")

    assert "tail" not in str(raised.value)
    assert "hunter2" not in str(raised.value)


def test_percent_encoded_password_is_decoded() -> None:
    address = parse_database_url("postgresql://postgres:p%40ss@127.0.0.1:5432/rag")

    assert address.password.get_secret_value() == "p@ss"
    assert address.host == "127.0.0.1"


def test_non_postgresql_url_is_refused() -> None:
    with pytest.raises(SetupError, match="not a PostgreSQL URL"):
        parse_database_url("sqlite:///mlflow.db")


def test_run_step_turns_a_setup_error_into_exit_code_one(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def step() -> None:
        raise SetupError("fix this one thing")

    assert run_step(step) == 1
    captured = capsys.readouterr()
    assert captured.err == "STOPPED  fix this one thing\n"
    assert "Traceback" not in captured.err


def test_run_step_turns_an_interrupt_into_exit_code_130() -> None:
    def step() -> None:
        raise KeyboardInterrupt

    assert run_step(step) == INTERRUPTED


def test_run_step_returns_zero_on_success() -> None:
    assert run_step(lambda: None) == 0


def test_run_command_captures_output_and_gives_no_stdin() -> None:
    result = run_command(
        ["python3", "-c", "import sys; print(repr(sys.stdin.read()))"], timeout_s=20
    )

    assert result.returncode == 0
    assert result.stdout.strip() == "''"


def test_run_command_names_a_missing_program() -> None:
    with pytest.raises(SetupError, match="not installed or not on the PATH"):
        run_command(["no-such-program-for-this-test"], timeout_s=5)


def test_run_command_stops_at_the_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def expire(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(cmd="podman info", timeout=30)

    monkeypatch.setattr(_shared.subprocess, "run", expire)

    with pytest.raises(SetupError, match="did not finish within 30 seconds"):
        run_command(["podman", "info"], timeout_s=30)
