"""Check the pages in ``docs/`` against the repo and against each other.

Every failure is reported, and the run then fails if there was one. With
``--stale`` it lists each hand-written page that is older than a file it
covers, and never fails. Run as ``uv run poe docs-check`` and
``uv run poe docs-stale``.

With ``--hook`` it answers Claude Code's ``Stop`` hook, which
``.claude/settings.json`` runs when a turn ends: it prints a message for the
user when uncommitted changes touch a file that a page covers, and nothing
otherwise.
"""

import argparse
import json
import posixpath
import re
import subprocess
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict

from ops._docs import (
    AUDIENCES,
    DOCS_FOLDER,
    ENV_EXAMPLE_FILE,
    FRONT_MATTER_KEYS,
    REGISTRY_FILE,
    DocsError,
    Page,
    page_paths,
    read_env_example,
    read_page,
    read_registry,
    read_tasks,
)
from ops._shared import ROOT, report, run_step
from ops.gen_docs import OPENAPI_FILE, api_description, changed_pages

DRAFT_NOTE = ":::warning[Draft]"
GIT_TIMEOUT_S = 30

_FENCE = re.compile(r"\s*(```|~~~)")
_INLINE_CODE = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"(!?)\[[^\]]*\]\(\s*([^)\s]+)[^)]*\)")
_SCHEME = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*:")
_TASK = re.compile(r"uv run poe ([a-z_][a-z0-9_-]*)")
_VARIABLE = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"((?:POSTGRES_|MLFLOW_)[A-Z0-9_]+|[A-Z][A-Z0-9_]*_(?:KEY|URL|URI))"
    r"(?![A-Za-z0-9_])"
)
_PLACEHOLDER = set("*<>{}$")
_TRAILING = ".,:;)"


class RepoFiles(BaseModel):
    """The files Git knows in the repo, and when each last changed."""

    model_config = ConfigDict(frozen=True)

    paths: frozenset[str]
    """Every file that is tracked, or untracked and not ignored, and is on disk."""

    uncommitted: frozenset[str]
    """The files among ``paths`` that differ from the last commit."""

    committed_at: dict[str, int]
    """The time of the last commit that touched each file, in seconds."""

    @property
    def top_level(self) -> frozenset[str]:
        """The name of every file and folder directly under the repo root."""
        return frozenset(path.split("/", 1)[0] for path in self.paths)

    def exists(self, path: str) -> bool:
        """Say whether ``path`` is a known file, or a folder that holds one."""
        folder = path.rstrip("/") + "/"
        return path in self.paths or any(
            known.startswith(folder) for known in self.paths
        )

    def matching(self, pattern: str) -> list[str]:
        """List the known files that a ``covers`` glob pattern matches."""
        return sorted(
            path for path in self.paths if PurePosixPath(path).full_match(pattern)
        )


def _git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ("git", *args),
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            check=False,
        )
    except FileNotFoundError:
        raise DocsError("`git` is not installed or not on the PATH.") from None
    except subprocess.TimeoutExpired:
        raise DocsError(
            f"`git {args[0]}` did not finish within {GIT_TIMEOUT_S} seconds."
        ) from None
    if result.returncode != 0:
        raise DocsError(
            f"`git {args[0]}` failed. The documentation checks need a Git repository."
        )
    return result.stdout


def read_repo_files(root: Path) -> RepoFiles:
    """Ask Git which files the repo holds and when each was last committed.

    Raises:
        DocsError: ``git`` is missing, or ``root`` is not inside a repository.
    """
    listed = _git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    paths = frozenset(
        path for path in listed.split("\0") if path and (root / path).is_file()
    )
    status = _git(root, "status", "--porcelain", "-z", "--untracked-files=all")
    uncommitted = frozenset(entry[3:] for entry in status.split("\0") if len(entry) > 3)
    committed_at: dict[str, int] = {}
    if _git(root, "rev-list", "--all", "--max-count=1").strip():
        log = _git(root, "log", "--format=%x01%ct", "--name-only")
        time = 0
        for line in log.splitlines():
            if line.startswith("\x01"):
                time = int(line[1:])
            elif line:
                committed_at.setdefault(line, time)
    return RepoFiles(
        paths=paths, uncommitted=uncommitted & paths, committed_at=committed_at
    )


def prose_lines(page: Page) -> Iterator[tuple[int, str]]:
    """Yield each body line outside a fenced code block, with its line number."""
    fenced = False
    for offset, line in enumerate(page.body.split("\n")):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            yield page.body_line + offset, line


def check_front_matter(page: Page) -> list[str]:
    """Check the keys of a page's front matter and the form of each value."""
    front = page.front
    problems: list[str] = []
    for key in front:
        if key not in FRONT_MATTER_KEYS:
            allowed = ", ".join(FRONT_MATTER_KEYS)
            problems.append(f"front matter key `{key}` is not one of: {allowed}")
    title = front.get("title")
    if not (isinstance(title, str) and title):
        problems.append("front matter needs a `title`")
    if front.get("audience") not in AUDIENCES:
        problems.append(f"`audience` must be one of: {', '.join(AUDIENCES)}")
    if "covers" in front and not page.covers:
        problems.append("`covers` must be a list with at least one entry")
    if "generated" in front and not page.generated:
        problems.append("`generated` may only be `true`")
    if "workflow" in front and not page.workflow:
        problems.append("`workflow` must be one workflow id")
    if page.generated == ("covers" in front):
        problems.append("a page has either `generated: true` or a `covers` list")
    return [f"{page.path}:1: {problem}" for problem in problems]


def check_links(page: Page, files: RepoFiles) -> list[str]:
    """Check that every relative link and image resolves inside ``docs/``.

    A link to a page must be a file path that ends in ``.md``. Links with a
    scheme, such as ``https:``, and links to a heading on the same page are
    not checked.
    """
    problems: list[str] = []
    for number, line in prose_lines(page):
        for image, target in _LINK.findall(_INLINE_CODE.sub("", line)):
            if _SCHEME.match(target) or target.startswith("#"):
                continue
            where = f"{page.path}:{number}: `{target}`"
            path = target.split("#", 1)[0]
            if path.startswith("/"):
                problems.append(f"{where} must be a relative path")
                continue
            if not image and not path.endswith(".md"):
                problems.append(f"{where} must link to a page by its `.md` file path")
                continue
            resolved = posixpath.normpath(posixpath.join(str(page.path.parent), path))
            if not resolved.startswith(f"{DOCS_FOLDER}/"):
                problems.append(f"{where} leaves `{DOCS_FOLDER}/`")
            elif resolved not in files.paths:
                problems.append(f"{where} points at no file")
    return problems


def check_claims(
    page: Page, files: RepoFiles, tasks: frozenset[str], variables: frozenset[str]
) -> list[str]:
    """Check the tasks, paths and variable names a page puts in inline code.

    A path is checked when it starts with a file or folder at the repo root.
    A path that holds a placeholder or a glob character is not checked.
    """
    problems: list[str] = []
    top_level = files.top_level
    for number, line in prose_lines(page):
        for span in _INLINE_CODE.findall(line):
            where = f"{page.path}:{number}:"
            for task in _TASK.findall(span):
                if task not in tasks:
                    problems.append(f"{where} `uv run poe {task}` is not a task")
            for name in _VARIABLE.findall(span):
                if name not in variables:
                    problems.append(f"{where} `{name}` is not in {ENV_EXAMPLE_FILE}")
            for word in span.split():
                path = word.rstrip(_TRAILING)
                if _PLACEHOLDER & set(path) or _SCHEME.match(path):
                    continue
                if path.split("/", 1)[0] in top_level and not files.exists(path):
                    problems.append(f"{where} `{path}` does not exist")
    return problems


def check_covers(page: Page, files: RepoFiles) -> list[str]:
    """Check that every ``covers`` entry matches a file.

    A page that carries a Draft note is exempt. A note shown as an example
    inside a code block does not count.
    """
    if any(line.strip() == DRAFT_NOTE for _, line in prose_lines(page)):
        return []
    return [
        f"{page.path}:1: `covers` entry `{pattern}` matches no file"
        for pattern in page.covers
        if not files.matching(pattern)
    ]


def check_registry(root: Path, pages: Sequence[Page], files: RepoFiles) -> list[str]:
    """Check the workflow registry against itself and against the pages.

    Raises:
        DocsError: The registry file is missing or is not valid TOML.
    """
    workflows, problems = read_registry(root)
    by_path = {str(page.path): page for page in pages}
    ids = Counter(workflow.id for workflow in workflows)
    for workflow_id, count in ids.items():
        if count > 1:
            problems.append(
                f"{REGISTRY_FILE}: id `{workflow_id}` appears {count} times"
            )

    documented_pages: Counter[str] = Counter()
    for workflow in workflows:
        where = f"{REGISTRY_FILE}: workflow `{workflow.id}`:"
        path = f"{DOCS_FOLDER}/{workflow.page}"
        if workflow.page and path not in files.paths:
            problems.append(f"{where} page `{workflow.page}` does not exist")
        if workflow.status != "documented":
            continue
        if not workflow.page:
            problems.append(f"{where} is `documented` and names no page")
            continue
        documented_pages[workflow.page] += 1
        page = by_path.get(path)
        if page is not None and page.workflow != workflow.id:
            problems.append(
                f"{where} is `documented`, and `{path}` lacks "
                f"`workflow: {workflow.id}` in its front matter"
            )
    for name, count in documented_pages.items():
        if count > 1:
            problems.append(
                f"{REGISTRY_FILE}: {count} `documented` workflows name the page "
                f"`{name}`. A page documents one workflow"
            )

    for page in pages:
        if page.workflow is not None and page.workflow not in ids:
            problems.append(
                f"{page.path}:1: `workflow: {page.workflow}` is not an id in "
                f"{REGISTRY_FILE}"
            )
    return problems


def _read_pages(root: Path) -> tuple[list[Page], list[str]]:
    pages: list[Page] = []
    problems: list[str] = []
    for path in page_paths(root):
        try:
            pages.append(read_page(root, path))
        except DocsError as error:
            problems.append(str(error))
    return pages, problems


HTTP_METHODS = frozenset({"get", "put", "post", "delete", "patch", "head", "options"})


def check_api(document: dict[str, Any]) -> list[str]:
    """Check that an OpenAPI document describes everything a caller meets.

    Every operation needs a summary, a description and a tag. Every parameter,
    every response and every property of every schema needs a description.

    Returns:
        One message for each thing that lacks a description.
    """
    problems: list[str] = []
    for path, operations in document.get("paths", {}).items():
        for method, operation in operations.items():
            if method not in HTTP_METHODS:
                continue
            where = f"{OPENAPI_FILE}: {method.upper()} {path}"
            problems += [
                f"{where} has no {part}"
                for part in ("summary", "description", "tags")
                if not operation.get(part)
            ]
            problems += [
                f"{where}: parameter `{parameter.get('name')}` has no description"
                for parameter in operation.get("parameters", [])
                if not parameter.get("description")
            ]
            problems += [
                f"{where}: response {status} has no description"
                for status, response in operation.get("responses", {}).items()
                if not response.get("description")
            ]
    schemas = document.get("components", {}).get("schemas", {})
    for name, schema in schemas.items():
        problems += [
            f"{OPENAPI_FILE}: `{name}.{field}` has no description"
            for field, body in schema.get("properties", {}).items()
            if not body.get("description")
        ]
    return problems


def check_docs(root: Path, *, api: Callable[[], str] | None = None) -> list[str]:
    """Run every documentation check under ``root``.

    Args:
        root: The repo to check.
        api: Returns the text of ``openapi.json``. With it, the committed file
            is compared with that text, and the text is checked by
            ``check_api``. Without it, the API description is not checked.

    Returns:
        One message for each failure, in the order the checks ran. Empty when
        every check passes.

    Raises:
        DocsError: ``root`` is not a Git repository, or a source that every
            check depends on is missing.
    """
    files = read_repo_files(root)
    pages, problems = _read_pages(root)

    try:
        problems += [
            f"{path}: differs from what `uv run poe docs-gen` writes"
            for path in changed_pages(root, api=api)
        ]
    except DocsError as error:
        problems.append(str(error))
    if api is not None:
        problems += check_api(json.loads(api()))

    for name in sorted(files.paths):
        if not name.startswith(f"{DOCS_FOLDER}/"):
            continue
        if name.endswith(".mdx"):
            problems.append(f"{name}: a page must have the `.md` extension")
        if name.endswith("/_category_.json"):
            problems.append(f"{name}: page order is not set in this repo")

    tasks = frozenset(task.name for task in read_tasks(root))
    variables = frozenset(variable.name for variable in read_env_example(root))
    for page in pages:
        problems += check_front_matter(page)
        problems += check_links(page, files)
        problems += check_claims(page, files, tasks, variables)
        problems += check_covers(page, files)
    problems += check_registry(root, pages, files)
    return problems


def stale_pages(
    root: Path, *, uncommitted_only: bool = False
) -> dict[PurePosixPath, list[str]]:
    """Find each hand-written page that is older than a file it covers.

    A covered file is newer when its last commit is later than the page's, or
    when it has uncommitted changes and the page has none.

    Args:
        root: The repo root.
        uncommitted_only: Count a covered file as newer only when it has
            uncommitted changes.

    Returns:
        The covered files that are newer, keyed by page. Pages with none are
        left out.

    Raises:
        DocsError: ``root`` is not a Git repository.
    """
    files = read_repo_files(root)
    pages, _ = _read_pages(root)
    stale: dict[PurePosixPath, list[str]] = {}
    for page in pages:
        name = str(page.path)
        if page.generated or name in files.uncommitted:
            continue
        page_time = files.committed_at.get(name, 0)
        covered = {path for pattern in page.covers for path in files.matching(pattern)}
        newer = sorted(
            path
            for path in covered - {name}
            if path in files.uncommitted
            or (not uncommitted_only and files.committed_at.get(path, 0) > page_time)
        )
        if newer:
            stale[page.path] = newer
    return stale


def hook_output(root: Path) -> str | None:
    """Build the answer to Claude Code's ``Stop`` hook.

    Returns:
        A JSON object whose ``systemMessage`` names each page that covers a
        file with uncommitted changes, or None when there is no such page.

    Raises:
        DocsError: ``root`` is not a Git repository.
    """
    stale = stale_pages(root, uncommitted_only=True)
    if not stale:
        return None
    pages = ", ".join(str(page) for page in stale)
    message = (
        "Docs may be out of date. Uncommitted changes touch files that these "
        f"pages cover: {pages}. Run /agent-kit:sync-docs."
    )
    return json.dumps({"systemMessage": message})


def _hook_step(root: Path) -> None:
    output = hook_output(root)
    if output is not None:
        print(output, flush=True)


def _check_step(root: Path) -> None:
    problems = check_docs(root, api=api_description)
    for problem in problems:
        report(f"FAILED   {problem}")
    if problems:
        raise DocsError(f"{len(problems)} documentation check(s) failed.")
    report("ok       every documentation check passes")


def _stale_step(root: Path) -> None:
    stale = stale_pages(root)
    for page, newer in stale.items():
        report(f"stale    {page}: {', '.join(newer)}")
    if not stale:
        report("ok       no page is older than a file it covers")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``python -m ops.docs_check``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stale",
        action="store_true",
        help="list pages older than a file they cover; always exits 0",
    )
    parser.add_argument(
        "--hook",
        action="store_true",
        help="answer Claude Code's Stop hook; prints JSON or nothing",
    )
    args = parser.parse_args(argv)
    if args.hook:
        return run_step(lambda: _hook_step(ROOT))
    if args.stale:
        return run_step(lambda: _stale_step(ROOT))
    return run_step(lambda: _check_step(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
