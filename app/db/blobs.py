"""Uploaded files on disk, each stored once under the SHA-256 hash of its bytes.

A file derived from an upload, such as its stored parse, sits beside the
original under the same hash with a suffix.
"""

import hashlib
import re
from pathlib import Path

from app.settings import get_settings

_HASH = re.compile(r"[0-9a-f]{64}")
_SUFFIX = re.compile(r"(\.[a-z0-9]+)*")

_root: Path | None = None


def content_hash(data: bytes) -> str:
    """Return the SHA-256 hash of ``data`` as 64 lowercase hex characters."""
    return hashlib.sha256(data).hexdigest()


class BlobStore:
    """Files in one folder, named by the hash of the upload they belong to."""

    def __init__(self, root: Path) -> None:
        """Use ``root`` as the folder. It is created on the first write."""
        self.root = root

    def path(self, digest: str, suffix: str = "") -> Path:
        """Return where the file for ``digest`` lives.

        Args:
            digest: A hash from ``content_hash``.
            suffix: Empty for the upload itself, or a suffix such as
                ``.parse.json`` for a file derived from it.

        Raises:
            ValueError: ``digest`` is not a SHA-256 hash, or ``suffix`` holds
                anything but dots, lowercase letters and digits.
        """
        if not _HASH.fullmatch(digest):
            raise ValueError("A blob is named by a 64-character SHA-256 hash.")
        if not _SUFFIX.fullmatch(suffix):
            raise ValueError("A blob suffix holds dots, lowercase letters and digits.")
        return self.root / digest[:2] / f"{digest}{suffix}"

    def put(self, data: bytes) -> str:
        """Store an upload and return its hash. The same bytes are stored once."""
        digest = content_hash(data)
        self.write(digest, "", data)
        return digest

    def write(self, digest: str, suffix: str, data: bytes) -> None:
        """Write the file for ``digest`` and ``suffix``, replacing any earlier one."""
        target = self.path(digest, suffix)
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(f"{target.name}.partial")
        partial.write_bytes(data)
        # A reader sees the whole file or none of it.
        partial.replace(target)

    def read(self, digest: str, suffix: str = "") -> bytes:
        """Return the bytes of a stored file.

        Raises:
            FileNotFoundError: No such file is stored.
        """
        return self.path(digest, suffix).read_bytes()

    def exists(self, digest: str, suffix: str = "") -> bool:
        """Say whether a file is stored for ``digest`` and ``suffix``."""
        return self.path(digest, suffix).is_file()

    def delete(self, digest: str) -> int:
        """Delete the upload for ``digest`` and every file derived from it.

        Returns:
            How many files were deleted.
        """
        folder = self.path(digest).parent
        if not folder.is_dir():
            return 0
        removed = 0
        for file in folder.iterdir():
            if file.name == digest or file.name.startswith(f"{digest}."):
                file.unlink()
                removed += 1
        return removed


def configure(root: Path) -> None:
    """Keep uploaded files in ``root`` in place of the folder in the settings."""
    global _root
    _root = root


def blob_store() -> BlobStore:
    """Return the store for the configured folder, or the one in the settings."""
    return BlobStore(_root if _root is not None else get_settings().blob_root)
