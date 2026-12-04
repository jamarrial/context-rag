import pytest
from huggingface_hub.errors import IncompleteSnapshotError, LocalEntryNotFoundError

from ops._shared import SetupError
from ops.pull_models import pull_model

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
