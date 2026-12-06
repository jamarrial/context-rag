import httpx2
import pytest
from huggingface_hub.errors import (
    IncompleteSnapshotError,
    LocalEntryNotFoundError,
    RepositoryNotFoundError,
)

from ops._shared import DOCLING_LAYOUT_REPO, DOCLING_TABLE_REPO, SetupError
from ops.pull_models import (
    download_docling_layout,
    download_docling_tables,
    pull_model,
)

REPO = "example-org/example-model"


def test_returns_the_snapshot_folder_when_the_model_is_available() -> None:
    def download(repo_id: str) -> str:
        return f"/cache/{repo_id}"

    assert pull_model(REPO, download=download) == f"/cache/{REPO}"


def test_stops_when_offline_and_the_model_is_not_cached() -> None:
    def download(repo_id: str) -> str:
        raise LocalEntryNotFoundError("not in the cache and the Hub cannot be reached")

    with pytest.raises(SetupError, match="not in the local cache") as raised:
        pull_model(REPO, download=download)

    assert REPO in str(raised.value)


def test_stops_when_offline_and_the_model_is_partly_cached() -> None:
    def download(repo_id: str) -> str:
        raise IncompleteSnapshotError(
            "files are missing", snapshot_path="/cache/partial"
        )

    with pytest.raises(SetupError, match="only partly downloaded"):
        pull_model(REPO, download=download)


def test_stops_with_the_catalog_hint_when_the_repository_does_not_exist() -> None:
    response = httpx2.Response(
        404, request=httpx2.Request("GET", "https://hub.invalid")
    )

    def download(repo_id: str) -> str:
        raise RepositoryNotFoundError("404 Not Found", response=response)

    with pytest.raises(SetupError, match=r"app/llm/models\.toml"):
        pull_model(REPO, download=download)


def test_a_missing_docling_repository_points_at_docling_not_the_catalog() -> None:
    response = httpx2.Response(
        404, request=httpx2.Request("GET", "https://hub.invalid")
    )

    def download(repo_id: str) -> str:
        raise RepositoryNotFoundError("404 Not Found", response=response)

    with pytest.raises(SetupError, match="the installed Docling package"):
        pull_model(REPO, download=download, named_in="the installed Docling package")


def test_the_pdf_model_downloads_find_what_is_already_cached() -> None:
    layout = download_docling_layout(DOCLING_LAYOUT_REPO)
    tables = download_docling_tables(DOCLING_TABLE_REPO)

    assert "docling-layout-heron" in layout
    assert "docling-models" in tables


def test_stops_cleanly_when_the_download_itself_fails() -> None:
    def download(repo_id: str) -> str:
        raise OSError(28, "No space left on device")

    with pytest.raises(SetupError, match="free disk space"):
        pull_model(REPO, download=download)
