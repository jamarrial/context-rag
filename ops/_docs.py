"""Read the documentation pages and the sources the reference pages come from.

This module is not a script. ``ops.gen_docs`` and ``ops.docs_check`` share it.
Every function takes the repo root, so a test can point it at a temporary tree.
"""

import re
import tomllib
from pathlib import Path, PurePosixPath
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ops._shared import SetupError

DOCS_FOLDER = "docs"
REGISTRY_FILE = "docs/workflows.toml"
ENV_EXAMPLE_FILE = ".env.example"
PYPROJECT_FILE = "pyproject.toml"
CATALOG_FILE = "app/llm/models.toml"

FRONT_MATTER_KEYS = ("title", "audience", "covers", "generated", "workflow")
AUDIENCES = ("user", "developer", "everyone")

Reader = Literal[
    "user",
    "validator",
    "policy-owner",
    "admin",
    "integrator",
    "operator",
    "contributor",
]
Group = Literal[
    "start",
    "prepare",
    "evaluate",
    "validate",
    "policies",
    "administer",
    "integrate",
    "run",
    "improve",
    "contribute",
]
Status = Literal["planned", "built", "documented"]

READERS: tuple[str, ...] = get_args(Reader)
GROUPS: tuple[str, ...] = get_args(Group)
STATUSES: tuple[str, ...] = get_args(Status)

FrontValue = str | bool | list[str]

_PAIR = re.compile(r"([a-z_]+):(?: (.*))?")
_LIST_ITEM = re.compile(r"\s+- (.+)")
_ASSIGNMENT = re.compile(r"([A-Z][A-Z0-9_]*)=.*")


class DocsError(SetupError):
    """A documentation source cannot be read. The message names what to fix."""


class Page(BaseModel):
    """One Markdown page under ``docs/``, split into front matter and body."""

    model_config = ConfigDict(frozen=True)

    path: PurePosixPath
    """Where the page is, relative to the repo root."""

    front: dict[str, FrontValue]
    """The front matter as written, before any rule is applied to it."""

    body: str
    """Everything after the closing line of the front matter."""

    body_line: int = Field(ge=1)
    """The line number in the file of the first line of ``body``."""

    @property
    def generated(self) -> bool:
        """Whether the front matter marks the page as generated."""
        return self.front.get("generated") is True

    @property
    def covers(self) -> list[str]:
        """The glob patterns of the source files this page describes."""
        value = self.front.get("covers")
        return value if isinstance(value, list) else []

    @property
    def workflow(self) -> str | None:
        """The id of the workflow this page documents, if it names one."""
        value = self.front.get("workflow")
        return value if isinstance(value, str) else None


class Task(BaseModel):
    """One entry of the task table in ``pyproject.toml``."""

    model_config = ConfigDict(frozen=True)

    name: str
    help: str | None
    """The task's ``help`` string, or None when it has none."""

    @property
    def public(self) -> bool:
        """Whether the task is meant to be run by name. Private names start with ``_``."""
        return not self.name.startswith("_")


class EnvVariable(BaseModel):
    """One variable of ``.env.example``. It holds the name and never the value."""

    model_config = ConfigDict(frozen=True)

    name: str
    comment: str
    """The comment lines directly above the variable, joined. Empty when absent."""


class Workflow(BaseModel):
    """One entry of the workflow registry, ``docs/workflows.toml``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    reader: Reader
    group: Group
    stage: int = Field(ge=0)
    """The build stage that delivers it. 0 means not scheduled."""

    status: Status
    page: str
    """The page that documents it, relative to ``docs/``. Empty when there is none."""

    mvp: bool
    """Whether the first release needs it documented."""

    entry: list[str]
    """How a reader reaches it: a screen, a route, a tool, a command or a file."""


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _scalar(value: str) -> str | bool:
    if value in ("true", "false"):
        return value == "true"
    return _unquote(value)


def parse_page(path: PurePosixPath, text: str) -> Page:
    """Split a page into front matter and body.

    Front matter is the block between two ``---`` lines at the top. Each line
    in it is ``key: value``, or ``key:`` followed by indented ``- item`` lines.

    Raises:
        DocsError: The page has no front matter, or a line in it has another form.
    """
    lines = text.split("\n")
    if lines[0] != "---":
        raise DocsError(f"{path}:1: the page does not start with front matter.")
    try:
        end = lines.index("---", 1)
    except ValueError:
        raise DocsError(f"{path}:1: the front matter is not closed.") from None

    front: dict[str, FrontValue] = {}
    items: list[str] | None = None
    for number, line in enumerate(lines[1:end], start=2):
        if item := _LIST_ITEM.fullmatch(line):
            if items is None:
                raise DocsError(f"{path}:{number}: a list item follows no `key:` line.")
            items.append(_unquote(item[1]))
        elif pair := _PAIR.fullmatch(line):
            key, value = pair[1], pair[2]
            if key in front:
                raise DocsError(f"{path}:{number}: `{key}` appears twice.")
            if value:
                items = None
                front[key] = _scalar(value)
            else:
                items = []
                front[key] = items
        else:
            raise DocsError(
                f"{path}:{number}: a front matter line must be `key: value` or a "
                "list item."
            )
    return Page(
        path=path, front=front, body="\n".join(lines[end + 1 :]), body_line=end + 2
    )


def page_paths(root: Path) -> list[PurePosixPath]:
    """List every Markdown page under ``docs/``, relative to the root, sorted."""
    folder = root / DOCS_FOLDER
    return sorted(
        PurePosixPath(path.relative_to(root).as_posix())
        for path in folder.rglob("*.md")
    )


def read_page(root: Path, path: PurePosixPath) -> Page:
    """Read and split one page.

    Raises:
        DocsError: The page's front matter cannot be parsed.
    """
    return parse_page(path, (root / path).read_text(encoding="utf-8"))


def read_tasks(root: Path) -> list[Task]:
    """List the tasks of ``[tool.poe.tasks]`` in ``pyproject.toml``, in file order.

    Raises:
        DocsError: ``pyproject.toml`` is missing or is not valid TOML.
    """
    table = _load_toml(root, PYPROJECT_FILE).get("tool", {}).get("poe", {}).get("tasks")
    if not isinstance(table, dict):
        return []
    return [
        Task(name=name, help=body.get("help") if isinstance(body, dict) else None)
        for name, body in table.items()
    ]


def read_env_example(root: Path) -> list[EnvVariable]:
    """List the variables of ``.env.example`` with the comment above each.

    A comment belongs to a variable when no blank line separates them.

    Raises:
        DocsError: ``.env.example`` is missing.
    """
    try:
        text = (root / ENV_EXAMPLE_FILE).read_text(encoding="utf-8")
    except OSError:
        raise DocsError(f"{ENV_EXAMPLE_FILE} is missing.") from None
    variables: list[EnvVariable] = []
    comment: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            comment.append(line.lstrip("#").strip())
            continue
        if match := _ASSIGNMENT.fullmatch(line):
            variables.append(EnvVariable(name=match[1], comment=" ".join(comment)))
        comment = []
    return variables


def read_registry(root: Path) -> tuple[list[Workflow], list[str]]:
    """Read the workflow registry.

    Returns:
        The entries that are valid, in file order, and one message for each
        entry that is not.

    Raises:
        DocsError: The registry file is missing or is not valid TOML.
    """
    entries = _load_toml(root, REGISTRY_FILE).get("workflow", [])
    workflows: list[Workflow] = []
    problems: list[str] = []
    for position, entry in enumerate(entries, start=1):
        try:
            workflows.append(Workflow.model_validate(entry))
        except ValidationError as error:
            name = (
                entry.get("id", f"number {position}")
                if isinstance(entry, dict)
                else f"number {position}"
            )
            for detail in error.errors():
                field = ".".join(str(part) for part in detail["loc"]) or "entry"
                problems.append(
                    f"{REGISTRY_FILE}: workflow `{name}`: `{field}`: {detail['msg']}"
                )
    return workflows, problems


def _load_toml(root: Path, name: str) -> dict[str, Any]:
    try:
        with (root / name).open("rb") as file:
            return tomllib.load(file)
    except OSError:
        raise DocsError(f"{name} is missing.") from None
    except tomllib.TOMLDecodeError as error:
        raise DocsError(f"{name} is not valid TOML: {error}") from None
