"""Download the models the application runs in-process.

These are the retrieval models named in the model catalog and the two models
Docling loads to read a PDF. All of them go to the Hugging Face cache. A model
already there costs one small network call, and none at all when the Hub
cannot be reached. Run as ``uv run poe models``.
"""

from collections.abc import Callable

from huggingface_hub import snapshot_download
from huggingface_hub.errors import (
    HfHubHTTPError,
    IncompleteSnapshotError,
    LocalEntryNotFoundError,
    RepositoryNotFoundError,
)

from ops._shared import (
    DOCLING_LAYOUT_REPO,
    DOCLING_TABLE_REPO,
    SetupError,
    load_retrieval_models,
    report,
    run_step,
)

RETRY = "Then run `uv run poe models` again."


def pull_model(
    repo_id: str,
    *,
    download: Callable[[str], str] = snapshot_download,
    named_in: str = "app/llm/models.toml",
) -> str:
    """Make sure one model repository is fully in the local cache.

    Args:
        repo_id: The Hugging Face repository.
        download: Fetches the repository and returns its folder.
        named_in: Where the repository's name comes from, for the message
            shown when the Hub does not have it.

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
            f"Check the name in {named_in}."
        ) from error
    except (HfHubHTTPError, OSError) as error:
        raise SetupError(
            f"Downloading `{repo_id}` failed ({type(error).__name__}). Check the "
            f"network and the free disk space. {RETRY}"
        ) from error


def download_docling_layout(repo_id: str) -> str:
    """Fetch Docling's page-layout model at the revision Docling loads."""
    from docling.datamodel.pipeline_options import LayoutObjectDetectionOptions
    from docling.models.utils.hf_model_download import download_hf_model

    spec = LayoutObjectDetectionOptions().model_spec
    return str(download_hf_model(repo_id=repo_id, revision=spec.revision))


def download_docling_tables(repo_id: str) -> str:
    """Fetch Docling's table model. Docling fixes its repository and revision."""
    from docling.models.stages.table_structure.table_structure_model import (
        TableStructureModel,
    )

    return str(TableStructureModel.download_models())


def _step() -> None:
    retrieval = load_retrieval_models()
    for role, repo_id in (
        ("embedder", retrieval.embedder),
        ("reranker", retrieval.reranker),
    ):
        pull_model(repo_id)
        report(f"ok       {role} `{repo_id}` is cached")
    for role, repo_id, download in (
        ("PDF layout model", DOCLING_LAYOUT_REPO, download_docling_layout),
        ("PDF table model", DOCLING_TABLE_REPO, download_docling_tables),
    ):
        pull_model(repo_id, download=download, named_in="the installed Docling package")
        report(f"ok       {role} `{repo_id}` is cached")


def main() -> int:
    """Entry point for ``python -m ops.pull_models``."""
    return run_step(_step)


if __name__ == "__main__":
    raise SystemExit(main())
