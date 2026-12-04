"""Download the retrieval models named in the model catalog.

A model already in the Hugging Face cache costs one small network call, and
none at all when the Hub cannot be reached. Run as ``uv run poe models``.
"""

from collections.abc import Callable

from huggingface_hub import snapshot_download
from huggingface_hub.errors import (
    HfHubHTTPError,
    IncompleteSnapshotError,
    LocalEntryNotFoundError,
    RepositoryNotFoundError,
)

from ops._shared import SetupError, load_retrieval_models, report, run_step

RETRY = "Then run `uv run poe models` again."


def pull_model(
    repo_id: str, *, download: Callable[[str], str] = snapshot_download
) -> str:
    """Make sure one model repository is fully in the local cache.

    Returns:
        The folder that holds the cached snapshot.

    Raises:
        SetupError: The model cannot be found, or cannot be downloaded and is
            missing or incomplete in the cache.
    """
    try:
        return download(repo_id)
    except IncompleteSnapshotError as error:
        raise SetupError(
            f"`{repo_id}` is only partly downloaded and the Hugging Face Hub cannot "
            f"be reached. Connect to the network. {RETRY}"
        ) from error
    except LocalEntryNotFoundError as error:
        raise SetupError(
            f"`{repo_id}` is not in the local cache and the Hugging Face Hub cannot "
            f"be reached. Connect to the network. {RETRY}"
        ) from error
    except RepositoryNotFoundError as error:
        raise SetupError(
            f"`{repo_id}` was not found on the Hugging Face Hub, or it needs a login. "
            "Check the name in app/llm/models.toml."
        ) from error
    except (HfHubHTTPError, OSError) as error:
        raise SetupError(
            f"Downloading `{repo_id}` failed ({type(error).__name__}). Check the "
            f"network and the free disk space. {RETRY}"
        ) from error


def _step() -> None:
    retrieval = load_retrieval_models()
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
