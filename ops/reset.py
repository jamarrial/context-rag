"""Remove setup state, one level at a time.

``uv run poe reset``           the database container
``uv run poe reset --data``    also the data volume, ``mlartifacts/`` and ``var/``
``uv run poe reset --all``     also ``.venv`` and tool caches

Two flags add to any level: ``--env`` deletes ``.env`` and always the data
volume with it, and ``--models`` deletes the retrieval models and Docling's
two PDF models from the shared Hugging Face cache. Removing something that is already gone is not an error.

Only the paths listed in this module are ever deleted.
"""

import argparse
import shutil
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Protocol

from huggingface_hub import scan_cache_dir
from huggingface_hub.errors import CacheNotFound
from pydantic import BaseModel, ConfigDict

from ops._shared import (
    DOCLING_LAYOUT_REPO,
    DOCLING_TABLE_REPO,
    INTERRUPTED,
    ROOT,
    SetupError,
    load_retrieval_models,
    report,
    run_command,
    stop,
)

ENV_FILE = ".env"
VENV = ".venv"
# `var` holds uploaded files. It is the default of BLOB_DIR in .env.example.
UPLOADS = "var"
DATA_PATHS = ("mlartifacts", UPLOADS)
CACHE_PATHS = (".pytest_cache", ".ruff_cache", ".mypy_cache", "__pycache__")
# Bytecode folders are removed from these folders only, matched by exact name.
SOURCE_FOLDERS = ("app", "ops", "scripts", "tests", "evals", "migrations", "ui")
COMPOSE_TIMEOUT_S = 120.0


class ResetOptions(BaseModel):
    """The flags given on the command line."""

    model_config = ConfigDict(frozen=True)

    data: bool = False
    everything: bool = False
    env: bool = False
    models: bool = False
    yes: bool = False


class ResetPlan(BaseModel):
    """Exactly what one reset run removes."""

    model_config = ConfigDict(frozen=True)

    volume: bool
    paths: tuple[str, ...]
    bytecode: bool
    venv: bool
    model_repos: tuple[str, ...]

    @property
    def needs_confirmation(self) -> bool:
        """Whether the run deletes something that is not rebuilt for free."""
        return self.volume or ENV_FILE in self.paths or bool(self.model_repos)


class CachedRevision(Protocol):
    """The part of a Hugging Face cached revision that reset reads."""

    @property
    def commit_hash(self) -> str:
        """The full hash of the commit this revision holds."""


class CachedRepo(Protocol):
    """The part of a Hugging Face cached repository that reset reads."""

    @property
    def repo_id(self) -> str:
        """The repository's name on the Hub, such as ``org/model``."""

    @property
    def repo_type(self) -> str:
        """The kind of repository: ``model``, ``dataset`` or ``space``."""

    @property
    def revisions(self) -> Iterable[CachedRevision]:
        """Every revision of the repository that is in the cache."""


class DeleteStrategy(Protocol):
    """A prepared cache deletion. Nothing is removed until ``execute`` runs."""

    def execute(self) -> None:
        """Delete the prepared revisions from disk."""


class ModelCache(Protocol):
    """The part of the Hugging Face cache report that reset uses."""

    @property
    def repos(self) -> Iterable[CachedRepo]:
        """Every repository in the cache."""

    def delete_revisions(self, *revisions: str) -> DeleteStrategy:
        """Prepare the deletion of the revisions with these commit hashes."""


def plan_reset(options: ResetOptions, model_repos: Sequence[str]) -> ResetPlan:
    """Work out what to remove. The container is always removed.

    ``--all`` includes the data level, and ``--env`` always takes the data
    volume with it: a volume keeps the password it was created with, so it
    would reject the password of a newly generated ``.env``.
    """
    data = options.data or options.everything or options.env
    paths: list[str] = []
    if data:
        paths.extend(DATA_PATHS)
    if options.everything:
        paths.extend(CACHE_PATHS)
    if options.env:
        paths.append(ENV_FILE)
    return ResetPlan(
        volume=data,
        paths=tuple(paths),
        bytecode=options.everything,
        venv=options.everything,
        model_repos=tuple(model_repos) if options.models else (),
    )


def describe(plan: ResetPlan) -> list[str]:
    """List, in plain words, what the plan deletes."""
    lines = ["the database container"]
    if plan.volume:
        lines.append("the data volume: all application data and all MLflow traces")
    for path in plan.paths:
        if path == ENV_FILE:
            lines.append(".env: you will paste your API keys again")
        elif path == UPLOADS:
            lines.append(f"{UPLOADS}/: every uploaded file")
        else:
            lines.append(f"{path}/")
    if plan.bytecode:
        lines.append("__pycache__ folders in the source folders")
    if plan.venv:
        lines.append(".venv/")
    lines.extend(f"the cached model {repo}" for repo in plan.model_repos)
    return lines


def confirmed(
    plan: ResetPlan,
    options: ResetOptions,
    *,
    ask: Callable[[str], str] = input,
    interactive: bool | None = None,
) -> bool:
    """Ask before deleting data, unless ``--yes`` was given or nothing needs asking.

    Raises:
        SetupError: Confirmation is needed and there is no terminal to ask on.
    """
    if options.yes or not plan.needs_confirmation:
        return True
    if not (sys.stdin.isatty() if interactive is None else interactive):
        raise SetupError(
            "This reset deletes data and there is no terminal to confirm on. "
            "Pass --yes to confirm."
        )
    report("This will delete:")
    for line in describe(plan):
        report(f"  - {line}")
    return ask("Type yes to continue: ").strip().lower() == "yes"


def compose_down(*, volumes: bool) -> None:
    """Remove the Compose-managed container, and its named volume when asked.

    Raises:
        SetupError: Compose is unavailable or reports a failure.
    """
    args = ["podman", "compose", "down"]
    if volumes:
        args.append("--volumes")
    result = run_command(args, timeout_s=COMPOSE_TIMEOUT_S)
    if result.returncode != 0:
        raise SetupError(
            f"`{' '.join(args)}` failed. Run `uv run poe doctor` to check Podman."
        )


def purge_models(
    repo_ids: Sequence[str], *, scan: Callable[[], ModelCache] = scan_cache_dir
) -> list[str]:
    """Delete every cached revision of the named model repositories.

    Returns:
        The repositories that were found in the cache and removed.
    """
    try:
        cache = scan()
    except CacheNotFound:
        return []
    wanted = set(repo_ids)
    found = [
        repo
        for repo in cache.repos
        if repo.repo_type == "model" and repo.repo_id in wanted
    ]
    hashes = [revision.commit_hash for repo in found for revision in repo.revisions]
    if hashes:
        cache.delete_revisions(*hashes).execute()
    return sorted(repo.repo_id for repo in found)


def remove_path(root: Path, relative: str) -> bool:
    """Delete one allow-listed path under ``root``. Returns False if it was absent.

    Raises:
        SetupError: The path does not sit directly inside ``root``.
    """
    target = root / relative
    if target.parent != root:
        raise SetupError(
            f"Refusing to delete `{relative}`: it is not a top-level path."
        )
    return _remove(target)


def remove_bytecode(root: Path) -> int:
    """Delete ``__pycache__`` folders inside the source folders. Returns the count."""
    removed = 0
    for folder in SOURCE_FOLDERS:
        source = root / folder
        if not source.is_dir() or source.is_symlink():
            continue
        for cache in sorted(source.rglob("__pycache__")):
            removed += _remove(cache)
    return removed


def _remove(target: Path) -> bool:
    if target.is_symlink() or target.is_file():
        target.unlink()
        return True
    if target.is_dir():
        shutil.rmtree(target)
        return True
    return False


def execute(
    plan: ResetPlan,
    root: Path,
    *,
    down: Callable[..., None] = compose_down,
    purge: Callable[[Sequence[str]], list[str]] = purge_models,
) -> None:
    """Carry out the plan. ``.venv`` goes last, because this process runs from it."""
    down(volumes=plan.volume)
    report(
        "removed  the database container" + (" and data volume" if plan.volume else "")
    )
    for relative in plan.paths:
        state = "removed " if remove_path(root, relative) else "absent  "
        report(f"{state} {relative}")
    if UPLOADS in plan.paths:
        report(
            f"note     uploaded files are removed from {UPLOADS}/ only. A BLOB_DIR "
            "set to another folder is left as it is"
        )
    if plan.bytecode:
        report(f"removed  {remove_bytecode(root)} __pycache__ folders")
    if plan.model_repos:
        purged = purge(plan.model_repos)
        report(
            f"removed  {len(purged)} cached models: {', '.join(purged) or 'none found'}"
        )
    if plan.venv:
        # Nothing may be imported after this line: the interpreter's files are gone.
        state = "removed " if remove_path(root, VENV) else "absent  "
        print(f"{state} {VENV}", flush=True)


def parse_options(argv: Sequence[str] | None = None) -> ResetOptions:
    """Read the command-line flags."""
    parser = argparse.ArgumentParser(
        prog="uv run poe reset",
        description="Remove setup state. With no flag, only the database container.",
    )
    parser.add_argument(
        "--data",
        action="store_true",
        help="also the data volume, mlartifacts/ and var/",
    )
    parser.add_argument(
        "--all",
        dest="everything",
        action="store_true",
        help="also .venv and tool caches; includes --data",
    )
    parser.add_argument(
        "--env", action="store_true", help="also .env, and always the data volume"
    )
    parser.add_argument(
        "--models",
        action="store_true",
        help="also the cached retrieval models and PDF models",
    )
    parser.add_argument("--yes", action="store_true", help="do not ask before deleting")
    return ResetOptions(**vars(parser.parse_args(argv)))


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``python -m ops.reset``."""
    options = parse_options(argv)
    try:
        retrieval = load_retrieval_models()
        plan = plan_reset(
            options,
            [
                retrieval.embedder,
                retrieval.reranker,
                DOCLING_LAYOUT_REPO,
                DOCLING_TABLE_REPO,
            ],
        )
        if not confirmed(plan, options):
            stop("Nothing was deleted.")
            return 1
        execute(plan, ROOT)
    except SetupError as error:
        stop(str(error))
        return 1
    except KeyboardInterrupt:
        stop("interrupted")
        return INTERRUPTED
    print(f"next     uv run poe {'bootstrap' if plan.volume else 'up'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
