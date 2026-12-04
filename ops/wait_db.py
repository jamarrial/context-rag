"""Wait until PostgreSQL accepts the password in ``DATABASE_URL``.

Compose health checks differ between providers, so readiness is polled here.
Run as part of ``uv run poe up``.
"""

import time
from collections.abc import Callable

import psycopg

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

TIMEOUT_S = 60.0
INTERVAL_S = 1.0
ATTEMPT_TIMEOUT_S = 2

PASSWORD_FIX = (
    "PostgreSQL rejected the password in DATABASE_URL. Most likely the data volume "
    "was created under a different .env: PostgreSQL sets its password only once. "
    "Run `uv run poe doctor` to confirm the port belongs to this project. If it "
    "does, fix it with `uv run poe reset --data`, then `uv run poe bootstrap`. "
    "That deletes the database contents."
)


def attempt(address: DatabaseAddress) -> None:
    """Connect once to the maintenance database and close the connection.

    The maintenance database always exists, so a failure here is about the
    server or the password, never about a missing application database.
    """
    with connect(address, database=MAINTENANCE_DATABASE, timeout_s=ATTEMPT_TIMEOUT_S):
        pass


def wait_for_database(
    address: DatabaseAddress,
    *,
    timeout_s: float = TIMEOUT_S,
    interval_s: float = INTERVAL_S,
    try_once: Callable[[DatabaseAddress], None] = attempt,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """Poll until the server accepts a connection.

    Returns:
        The number of failed attempts before the one that succeeded.

    Raises:
        SetupError: The password is rejected, or the time runs out.
    """
    deadline = clock() + timeout_s
    failures = 0
    while True:
        try:
            try_once(address)
        except psycopg.OperationalError as error:
            if password_rejected(error):
                raise SetupError(PASSWORD_FIX) from error
            if clock() >= deadline:
                reason = (
                    str(error).strip().splitlines()[0]
                    if str(error).strip()
                    else "no reply"
                )
                raise SetupError(
                    f"PostgreSQL did not accept connections at {address.host}:{address.port} "
                    f"within {timeout_s:.0f} seconds ({reason}). "
                    "Look at `podman compose logs postgres`."
                ) from error
            failures += 1
            sleep(interval_s)
        else:
            return failures


def _step() -> None:
    settings = load_settings()
    address = parse_database_url(settings.database_url)
    failures = wait_for_database(address)
    retries = "1 retry" if failures == 1 else f"{failures} retries"
    state = "already up" if failures == 0 else f"up after {retries}"
    report(f"ok       PostgreSQL at {address.host}:{address.port} is {state}")


def main() -> int:
    """Entry point for ``python -m ops.wait_db``."""
    return run_step(_step)


if __name__ == "__main__":
    raise SystemExit(main())
