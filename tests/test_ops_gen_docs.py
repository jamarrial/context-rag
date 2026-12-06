import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from app.llm.catalog import ModelAlias, ModelCatalog, RetrievalModels
from ops._docs import (
    GROUPS,
    READERS,
    STATUSES,
    DocsError,
    EnvVariable,
    Task,
    Workflow,
    read_env_example,
    read_registry,
    read_tasks,
)
from ops._shared import ROOT
from ops.gen_docs import (
    COMMANDS_PAGE,
    GROUP_TITLES,
    OPENAPI_FILE,
    READER_TITLES,
    STATUS_TITLES,
    api_description,
    build_pages,
    changed_pages,
    commands_page,
    main,
    models_page,
    settings_page,
    workflows_page,
    write_pages,
)

SOURCES = (
    "pyproject.toml",
    ".env.example",
    "app/llm/models.toml",
    "docs/workflows.toml",
)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A temporary tree that holds a copy of the four generator sources."""
    for name in SOURCES:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    return tmp_path


def workflow(**changes: object) -> Workflow:
    values: dict[str, object] = {
        "id": "install",
        "title": "Install it",
        "reader": "operator",
        "group": "run",
        "stage": 2,
        "status": "built",
        "page": "build/getting-started.md",
        "mvp": True,
        "entry": ["uv run poe bootstrap"],
    }
    return Workflow.model_validate(values | changes)


def test_commands_page_lists_public_tasks_in_order_with_their_help() -> None:
    page = commands_page(
        [
            Task(name="check", help="Verify the stack"),
            Task(name="_wait-db", help=None),
            Task(name="lint", help="Check a|b"),
        ]
    )

    assert page.startswith("---\ntitle: Commands\naudience: developer\ngenerated: true")
    assert "| `check` | Verify the stack |\n| `lint` | Check a\\|b |" in page
    assert "_wait-db" not in page
    assert page.endswith("|\n")


def test_commands_page_stops_on_a_public_task_without_help() -> None:
    with pytest.raises(DocsError, match="`dev`"):
        commands_page([Task(name="dev", help=None)])


def test_settings_page_shows_names_and_comments() -> None:
    page = settings_page([EnvVariable(name="API_KEY", comment="You paste it.")])

    assert "| `API_KEY` | You paste it. |" in page


def test_settings_page_stops_on_a_variable_without_a_comment() -> None:
    with pytest.raises(DocsError, match="`API_KEY`"):
        settings_page([EnvVariable(name="API_KEY", comment="")])


def test_settings_page_never_shows_a_value(root: Path) -> None:
    (root / ".env.example").write_text(
        "# The key.\nAPI_KEY=secret-value\n", encoding="utf-8"
    )

    page = settings_page(read_env_example(root))

    assert "`API_KEY`" in page
    assert "secret-value" not in page


def test_a_blank_line_separates_a_comment_from_the_next_variable(root: Path) -> None:
    (root / ".env.example").write_text(
        "# File header.\n\n# First.\nONE=1\nTWO=2\n", encoding="utf-8"
    )

    assert read_env_example(root) == [
        EnvVariable(name="ONE", comment="First."),
        EnvVariable(name="TWO", comment=""),
    ]


def test_models_page_lists_aliases_and_retrieval_models() -> None:
    catalog = ModelCatalog(
        aliases={"evaluator": ModelAlias(candidates=["a:one", "b:two"])},
        retrieval=RetrievalModels(
            embedder="org/embed", reranker="org/rank", max_chunk_tokens=256
        ),
    )

    page = models_page(catalog)

    assert "| `evaluator` | `a:one`, `b:two` |" in page
    assert "| Embedder | `org/embed` |\n| Reranker | `org/rank` |" in page
    assert "| Most tokens in a chunk | 256 |" in page


def test_workflows_page_groups_in_registry_order_and_links_pages() -> None:
    page = workflows_page(
        [
            workflow(),
            workflow(
                id="sign-in",
                title="Sign in",
                reader="user",
                group="start",
                status="planned",
                page="",
                mvp=False,
            ),
        ]
    )

    assert page.index("## Start") < page.index("## Run it yourself")
    assert "| Sign in | User | Planned |  |" in page
    assert (
        "| [Install it](../build/getting-started.md) | Operator | "
        "Works, page in progress | Required |"
    ) in page
    assert "## Evaluate" not in page


def test_a_documented_workflow_shows_as_working() -> None:
    page = workflows_page([workflow(status="documented")])

    assert "| Operator | Works | Required |" in page


def test_every_registry_value_has_a_title() -> None:
    assert tuple(GROUP_TITLES) == GROUPS
    assert set(READER_TITLES) == set(READERS)
    assert tuple(STATUS_TITLES) == STATUSES


def test_registry_header_names_the_values_the_code_accepts() -> None:
    header = (ROOT / "docs/workflows.toml").read_text(encoding="utf-8")

    def listed(key: str) -> tuple[str, ...]:
        line = re.search(rf"^# {key}:\s+(.+)$", header, re.MULTILINE)
        assert line is not None
        return tuple(value.strip() for value in line[1].split("|"))

    assert listed("reader") == READERS
    assert listed("group") == GROUPS


def test_registry_reports_an_entry_with_a_value_outside_the_list(root: Path) -> None:
    path = root / "docs/workflows.toml"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            'status = "built"', 'status = "done"', 1
        ),
        encoding="utf-8",
    )

    workflows, problems = read_registry(root)

    assert len(problems) == 1
    assert "`install`" in problems[0]
    assert "`status`" in problems[0]
    assert all(entry.id != "install" for entry in workflows)
    with pytest.raises(DocsError, match="`install`"):
        build_pages(root)


def test_write_then_check_is_stable(root: Path) -> None:
    assert len(write_pages(root)) == 4
    assert write_pages(root) == []
    assert changed_pages(root) == []


def test_check_names_a_page_that_no_longer_matches_its_source(root: Path) -> None:
    write_pages(root)
    (root / COMMANDS_PAGE).write_text("edited by hand\n", encoding="utf-8")

    assert changed_pages(root) == [COMMANDS_PAGE]
    assert (root / COMMANDS_PAGE).read_text(encoding="utf-8") == "edited by hand\n"


def test_every_public_task_in_the_repo_has_help() -> None:
    assert [
        task.name for task in read_tasks(ROOT) if task.public and not task.help
    ] == []


def test_the_committed_reference_pages_match_their_sources() -> None:
    assert changed_pages(ROOT) == []


def test_main_with_check_exits_zero_when_pages_are_current(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--check"]) == 0
    assert "ok" in capsys.readouterr().out


def test_the_api_description_is_written_only_when_asked_for(root: Path) -> None:
    def api() -> str:
        return '{"openapi": "3.1.0"}\n'

    assert OPENAPI_FILE not in write_pages(root)
    assert write_pages(root, api=api) == [OPENAPI_FILE]
    assert (root / OPENAPI_FILE).read_text(encoding="utf-8") == api()
    assert changed_pages(root, api=api) == []
    assert changed_pages(root, api=lambda: '{"openapi": "3.2.0"}\n') == [OPENAPI_FILE]


def test_the_committed_api_description_matches_the_application() -> None:
    assert changed_pages(ROOT, api=api_description) == []


def test_operations_are_named_after_their_route_functions() -> None:
    document = json.loads((ROOT / OPENAPI_FILE).read_text(encoding="utf-8"))

    names = {
        operation["operationId"]
        for path in document["paths"].values()
        for operation in path.values()
    }
    assert {"create_experience", "upload_item", "search", "get_operation"} <= names
    assert document["info"]["version"] == read_version()


def read_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])


def test_the_api_description_is_built_without_env_settings_or_network() -> None:
    script = (
        "import app.settings as settings\n"
        "def refuse():\n"
        "    raise SystemExit('the settings were read')\n"
        "settings.get_settings = refuse\n"
        "from ops.gen_docs import api_description\n"
        "print('paths' in api_description())\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env={"PATH": os.environ["PATH"], "HF_HUB_OFFLINE": "1"},
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.strip().endswith("True")
