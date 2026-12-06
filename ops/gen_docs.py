"""Write the reference pages in ``docs/reference/`` from their sources.

Each page comes from one file: the task table in ``pyproject.toml``,
``.env.example``, ``app/llm/models.toml`` or ``docs/workflows.toml``. With
``--check`` nothing is written, and the run fails if a page would change.
Run as ``uv run poe docs-gen``.
"""

import argparse
import tomllib
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from pydantic import ValidationError

from app.llm.catalog import ModelCatalog
from ops._docs import (
    CATALOG_FILE,
    ENV_EXAMPLE_FILE,
    GROUPS,
    PYPROJECT_FILE,
    REGISTRY_FILE,
    DocsError,
    EnvVariable,
    Task,
    Workflow,
    read_env_example,
    read_registry,
    read_tasks,
)
from ops._shared import ROOT, report, run_step

COMMANDS_PAGE = PurePosixPath("docs/reference/commands.md")
SETTINGS_PAGE = PurePosixPath("docs/reference/settings.md")
MODELS_PAGE = PurePosixPath("docs/reference/models.md")
WORKFLOWS_PAGE = PurePosixPath("docs/reference/workflows.md")

GROUP_TITLES = {
    "start": "Start",
    "prepare": "Prepare an instance",
    "evaluate": "Evaluate",
    "validate": "Validate",
    "policies": "Manage policies",
    "administer": "Administer",
    "integrate": "Integrate",
    "run": "Run it yourself",
    "improve": "Improve it",
    "contribute": "Contribute",
}
READER_TITLES = {
    "user": "User",
    "validator": "Validator",
    "policy-owner": "Policy owner",
    "admin": "Administrator",
    "integrator": "Integrator",
    "operator": "Operator",
    "contributor": "Contributor",
}
STATUS_TITLES = {
    "planned": "Planned",
    "built": "Works, page in progress",
    "documented": "Works",
}

_NOTICE = """:::info[Generated page]

Written by `ops/gen_docs.py`. Do not edit it. Change the source, then run `uv run poe docs-gen`.

:::"""


def _page(title: str, audience: str, intro: str, sections: Sequence[str]) -> str:
    front = f"---\ntitle: {title}\naudience: {audience}\ngenerated: true\n---"
    parts = [f"{front}\n# {title}", _NOTICE, intro, *sections]
    return "\n\n".join(parts) + "\n"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
        *("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows),
    ]
    return "\n".join(lines)


def commands_page(tasks: Sequence[Task]) -> str:
    """Build the Commands page from the task table.

    A task whose name starts with an underscore is a step of another task and
    is left out.

    Raises:
        DocsError: A task that is listed has no ``help`` string.
    """
    rows: list[tuple[str, str]] = []
    for task in tasks:
        if not task.public:
            continue
        if not task.help:
            raise DocsError(
                f"Task `{task.name}` in {PYPROJECT_FILE} has no `help` string."
            )
        rows.append((f"`{task.name}`", task.help))
    return _page(
        "Commands",
        "developer",
        "Run each as `uv run poe <task>`. Generated from the task table in "
        f"`{PYPROJECT_FILE}`.",
        [_table(("Task", "What it does"), rows)],
    )


def settings_page(variables: Sequence[EnvVariable]) -> str:
    """Build the Settings page from the variables of ``.env.example``.

    The page shows each name and the comment above it, and never a value.

    Raises:
        DocsError: A variable has no comment line directly above it.
    """
    rows: list[tuple[str, str]] = []
    for variable in variables:
        if not variable.comment:
            raise DocsError(
                f"`{variable.name}` in {ENV_EXAMPLE_FILE} has no comment line "
                "directly above it."
            )
        rows.append((f"`{variable.name}`", variable.comment))
    return _page(
        "Settings",
        "developer",
        f"The variables in `.env`. Generated from `{ENV_EXAMPLE_FILE}`.",
        [_table(("Variable", "Purpose"), rows)],
    )


def models_page(catalog: ModelCatalog) -> str:
    """Build the Model aliases page from the model catalog."""
    aliases = [
        (f"`{name}`", ", ".join(f"`{candidate}`" for candidate in alias.candidates))
        for name, alias in catalog.aliases.items()
    ]
    retrieval = [
        ("Embedder", f"`{catalog.retrieval.embedder}`"),
        ("Reranker", f"`{catalog.retrieval.reranker}`"),
    ]
    chunking = [
        ("Most tokens in a chunk", str(catalog.retrieval.max_chunk_tokens)),
    ]
    return _page(
        "Model aliases",
        "developer",
        f"Which model does each job use. Generated from `{CATALOG_FILE}`. The first "
        "candidate is the default and the rest are fallbacks.",
        [
            _table(("Alias", "Candidates"), aliases),
            "## Retrieval models",
            "These run in-process. `uv run poe models` downloads them.",
            _table(("Role", "Model"), retrieval),
            "## Chunking",
            "Counted with the embedder's own tokenizer.",
            _table(("Limit", "Value"), chunking),
        ],
    )


def workflows_page(workflows: Sequence[Workflow]) -> str:
    """Build the Workflows page from the workflow registry.

    Groups appear in the registry's group order and rows in file order. A
    workflow that has a page links to it.
    """
    sections: list[str] = []
    for group in GROUPS:
        rows = [
            (
                f"[{workflow.title}](../{workflow.page})"
                if workflow.page
                else workflow.title,
                READER_TITLES[workflow.reader],
                STATUS_TITLES[workflow.status],
                "Required" if workflow.mvp else "",
            )
            for workflow in workflows
            if workflow.group == group
        ]
        if rows:
            sections.append(f"## {GROUP_TITLES[group]}")
            sections.append(
                _table(("Workflow", "For", "Status", "First release"), rows)
            )
    return _page(
        "Workflows",
        "everyone",
        "Everything a person or a program can do with Context RAG, and whether it "
        f"works yet. Generated from `{REGISTRY_FILE}`.",
        sections,
    )


def _read_catalog(root: Path) -> ModelCatalog:
    try:
        with (root / CATALOG_FILE).open("rb") as file:
            return ModelCatalog.model_validate(tomllib.load(file))
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise DocsError(
            f"{CATALOG_FILE} is missing or invalid ({type(error).__name__})."
        ) from error


def build_pages(root: Path) -> dict[PurePosixPath, str]:
    """Build every generated page from the sources under ``root``.

    Returns:
        The text of each page, keyed by its path relative to the root.

    Raises:
        DocsError: A source is missing or invalid, or lacks a description
            that a page needs.
    """
    workflows, problems = read_registry(root)
    if problems:
        raise DocsError("\n".join(problems))
    return {
        COMMANDS_PAGE: commands_page(read_tasks(root)),
        SETTINGS_PAGE: settings_page(read_env_example(root)),
        MODELS_PAGE: models_page(_read_catalog(root)),
        WORKFLOWS_PAGE: workflows_page(workflows),
    }


def changed_pages(root: Path) -> list[PurePosixPath]:
    """List the generated pages whose file differs from what would be written.

    Raises:
        DocsError: A source is missing or invalid.
    """
    changed: list[PurePosixPath] = []
    for path, text in build_pages(root).items():
        target = root / path
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            changed.append(path)
    return changed


def write_pages(root: Path) -> list[PurePosixPath]:
    """Write every generated page that differs from its source.

    Returns:
        The pages that were written.

    Raises:
        DocsError: A source is missing or invalid.
    """
    pages = build_pages(root)
    changed = changed_pages(root)
    for path in changed:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(pages[path], encoding="utf-8")
    return changed


def _step(root: Path, *, check: bool) -> None:
    if check:
        changed = changed_pages(root)
        if changed:
            names = ", ".join(str(path) for path in changed)
            raise DocsError(
                f"Out of date: {names}. Run `uv run poe docs-gen` and commit the "
                "result."
            )
        report("ok       every generated page matches its source")
        return
    written = write_pages(root)
    for path in written:
        report(f"wrote    {path}")
    if not written:
        report("ok       every generated page already matches its source")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``python -m ops.gen_docs``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="write nothing; fail if a generated page would change",
    )
    args = parser.parse_args(argv)
    return run_step(lambda: _step(ROOT, check=args.check))


if __name__ == "__main__":
    raise SystemExit(main())
