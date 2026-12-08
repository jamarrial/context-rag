import base64
from datetime import UTC, datetime
from uuid import uuid4

import cryptography.fernet
import pytest

from app.domain import paging
from app.domain.errors import RefusedError
from app.domain.paging import Cursor, page_size

CURSOR = Cursor(create_time=datetime(2026, 12, 7, 9, 30, tzinfo=UTC), id=uuid4())


def test_a_token_reads_back_as_the_cursor_it_was_made_from() -> None:
    assert Cursor.decode(CURSOR.encode()) == CURSOR


def test_a_token_shows_neither_the_time_nor_the_id_of_its_row() -> None:
    token = CURSOR.encode()

    raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
    assert str(CURSOR.id).encode() not in raw
    assert CURSOR.id.bytes not in raw
    assert b"2026-12-07" not in raw
    assert CURSOR.encode() != token


@pytest.mark.parametrize("change", ["cut", "swap", "nonsense"])
def test_an_altered_token_is_refused(change: str) -> None:
    token = CURSOR.encode()
    altered = {
        "cut": token[:-4],
        "swap": token[:20] + ("A" if token[20] != "A" else "B") + token[21:],
        "nonsense": "not-a-token",
    }[change]

    with pytest.raises(RefusedError) as raised:
        Cursor.decode(altered)

    assert raised.value.code == "INVALID_PAGE_TOKEN"


def test_a_token_older_than_its_time_limit_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = CURSOR.encode()
    an_hour_and_a_minute = 61 * 60
    clock = cryptography.fernet.time
    real_time = clock.time
    monkeypatch.setattr(clock, "time", lambda: real_time() + an_hour_and_a_minute)

    with pytest.raises(RefusedError) as raised:
        Cursor.decode(token)

    assert raised.value.code == "INVALID_PAGE_TOKEN"


def test_a_token_from_before_the_key_changed_is_refused() -> None:
    token = CURSOR.encode()

    paging.reset_key()

    with pytest.raises(RefusedError):
        Cursor.decode(token)
    assert Cursor.decode(CURSOR.encode()) == CURSOR


@pytest.mark.parametrize(
    ("asked", "given"),
    [(None, 20), (0, 20), (1, 1), (100, 100), (101, 100), (10**6, 100)],
)
def test_a_page_size_is_a_maximum_with_a_default_and_a_limit(
    asked: int | None, given: int
) -> None:
    assert page_size(asked) == given
