"""Download the retrieval models named in the model catalog.

A model already in the Hugging Face cache costs one small network call, and
none at all when the Hub cannot be reached. Run as ``uv run poe models``.
"""

from collections.abc import Callable

from huggingface_hub import snapshot_download
from huggingface_hub.errors import IncompleteSnapshotError, LocalEntryNotFoundError

from app.llm.catalog import load_catalog
from ops._shared import SetupError, report, run_step


def pull_model(
    repo_id: str, *, download: Callable[[str], str] = snapshot_download
) -> str:
    """Make sure one model repository is fully in the local cache.

    Returns:
        The folder that holds the cached snapshot.

    Raises:
        SetupError: The Hub cannot be reached and the model is missing or incomplete.
    """
    try:
        return download(repo_id)
    except IncompleteSnapshotError as error:
        raise SetupError(
            f"`{repo_id}` is only partly downloaded and the Hugging Face Hub cannot be "
            "reached. Connect to the network and run `uv run poe models` again."
        ) from error
    except LocalEntryNotFoundError as error:
        raise SetupError(
            f"`{repo_id}` is not in the local cache and the Hugging Face Hub cannot be "
            "reached. Connect to the network and run `uv run poe models` again."
        ) from error


def _step() -> None:
    retrieval = load_catalog().retrieval
    for role, repo_id in (
        ("embedder", retrieval.embedder),
        ("reranker", retrieval.reranker),
    ):
        pull_model(repo_id)
        report(f"ok       {role} `{repo_id}` is cached")


def main() -> int:
    """Entry point for ``python -m ops.pull_models``."""
    return run_step(_step)


if __name__ == "__main__":
    raise SystemExit(main())
