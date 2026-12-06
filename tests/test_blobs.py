from pathlib import Path

import pytest

from app.db import blobs
from app.db.blobs import BlobStore, blob_store, content_hash


def test_an_upload_is_stored_under_the_hash_of_its_bytes(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)

    digest = store.put(b"pay stub")

    assert digest == content_hash(b"pay stub")
    assert store.read(digest) == b"pay stub"
    assert store.path(digest) == tmp_path / digest[:2] / digest


def test_the_same_bytes_are_stored_once(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)

    first = store.put(b"pay stub")
    second = store.put(b"pay stub")

    assert first == second
    assert [path.name for path in tmp_path.rglob("*") if path.is_file()] == [first]


def test_a_derived_file_sits_beside_its_upload(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    digest = store.put(b"pay stub")

    store.write(digest, ".parse.json", b"{}")

    assert store.exists(digest, ".parse.json")
    assert store.read(digest, ".parse.json") == b"{}"
    assert store.path(digest, ".parse.json").parent == store.path(digest).parent


def test_delete_removes_an_upload_and_its_derived_files_only(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    digest = store.put(b"pay stub")
    store.write(digest, ".parse.json", b"{}")
    other = store.put(b"another file")

    removed = store.delete(digest)

    assert removed == 2
    assert not store.exists(digest)
    assert not store.exists(digest, ".parse.json")
    assert store.exists(other)
    assert store.delete(digest) == 0


@pytest.mark.parametrize("name", ["../../etc/passwd", "abc", "A" * 64, ""])
def test_a_name_that_is_not_a_hash_is_refused(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        BlobStore(tmp_path).path(name)


@pytest.mark.parametrize("suffix", ["/../x", ".PARSE", "parse", ".a/b"])
def test_a_suffix_that_could_leave_the_folder_is_refused(
    tmp_path: Path, suffix: str
) -> None:
    with pytest.raises(ValueError, match="suffix"):
        BlobStore(tmp_path).path("a" * 64, suffix)


def test_tests_never_use_the_folder_in_the_settings() -> None:
    from app.settings import get_settings

    assert blobs._root is not None
    assert blob_store().root != get_settings().blob_root
