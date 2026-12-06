import contextlib
import json
import os
import subprocess
from pathlib import Path, PurePosixPath

import pytest

from ops._docs import DocsError, parse_page
from ops.docs_check import (
    check_api,
    check_docs,
    hook_output,
    read_repo_files,
    stale_pages,
)
from ops.gen_docs import api_description, write_pages

PYPROJECT = """
[tool.poe.tasks.check]
help = "Verify the stack"
cmd = "pytest"

[tool.poe.tasks.docs-gen]
help = "Regenerate the reference pages"
cmd = "python -m ops.gen_docs"

[tool.poe.tasks.models]
help = "Download the retrieval models"
cmd = "python -m ops.pull_models"
"""
ENV_EXAMPLE = "# You paste it.\nAPI_KEY=\n"
CATALOG = """
[aliases.evaluator]
candidates = ["provider:model"]

[retrieval]
embedder = "org/embedder"
reranker = "org/reranker"
max_chunk_tokens = 256
"""
REGISTRY = """
[[workflow]]
id = "install"
title = "Install it"
reader = "operator"
group = "run"
stage = 2
status = "built"
page = "index.md"
mvp = true
entry = ["uv run poe check"]
"""
INDEX = """---
title: Home
audience: everyone
covers:
  - README.md
---
# Home

Run `uv run poe check`. Read `README.md`. Set `API_KEY`.
See the [commands](reference/commands.md) and [the site](https://example.com).
"""
INDEX_PAGE = PurePosixPath("docs/index.md")


def git(root: Path, *args: str, when: int | None = None) -> None:
    env = dict(os.environ)
    if when is not None:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = (
            f"@{1_700_000_000 + when} +0000"
        )
    subprocess.run(
        (
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            *args,
        ),
        cwd=root,
        env=env,
        check=True,
        capture_output=True,
    )


def write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def commit(root: Path, when: int, *names: str) -> None:
    git(root, "add", "--", *(names or (".",)))
    git(root, "commit", "-q", "-m", "change", when=when)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A committed tree in which every documentation check passes."""
    write(tmp_path, "pyproject.toml", PYPROJECT)
    write(tmp_path, ".env.example", ENV_EXAMPLE)
    write(tmp_path, "app/llm/models.toml", CATALOG)
    write(tmp_path, "docs/workflows.toml", REGISTRY)
    write(tmp_path, "README.md", "# Readme\n")
    write(tmp_path, "docs/index.md", INDEX)
    write_pages(tmp_path)
    git(tmp_path, "init", "-q")
    commit(tmp_path, 1_000)
    return tmp_path


def edit_index(root: Path, old: str, new: str) -> None:
    assert old in INDEX
    write(root, "docs/index.md", INDEX.replace(old, new))


def failures(root: Path) -> str:
    return "\n".join(check_docs(root))


def test_a_valid_tree_passes(root: Path) -> None:
    assert check_docs(root) == []


def test_every_failure_is_reported_not_only_the_first(root: Path) -> None:
    edit_index(root, "`README.md`", "`README.md` and `docs/missing.md`")
    write(root, "docs/extra.mdx", "x")

    assert len(check_docs(root)) == 2


def test_fails_when_a_generated_page_was_edited(root: Path) -> None:
    write(root, "docs/reference/commands.md", "---\ntitle: C\n---\nedited\n")

    assert "docs/reference/commands.md: differs" in failures(root)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("title: Home\n", "", "needs a `title`"),
        ("audience: everyone", "audience: nobody", "`audience` must be one of"),
        ("audience: everyone\n", "", "`audience` must be one of"),
        ("title: Home", "title: Home\nslug: /home", "key `slug` is not one of"),
        ("title: Home", "title: Home\nsidebar_position: 1", "key `sidebar_position`"),
        ("  - README.md\n", "", "`covers` must be a list"),
        ("title: Home", "title: Home\ngenerated: false", "may only be `true`"),
        ("title: Home", "title: Home\ngenerated: true", "either `generated: true` or"),
        ("covers:\n  - README.md\n", "", "either `generated: true` or"),
    ],
)
def test_fails_on_front_matter(root: Path, old: str, new: str, message: str) -> None:
    edit_index(root, old, new)

    assert message in failures(root)


@pytest.mark.parametrize("text", ["# No front matter\n", "---\ntitle: Home\n"])
def test_fails_when_front_matter_is_missing_or_unclosed(root: Path, text: str) -> None:
    write(root, "docs/index.md", text)

    assert "docs/index.md:1:" in failures(root)


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("docs/page.mdx", "must have the `.md` extension"),
        ("docs/use/_category_.json", "page order is not set in this repo"),
    ],
)
def test_fails_on_a_file_the_site_would_treat_specially(
    root: Path, name: str, message: str
) -> None:
    write(root, name, "{}")

    assert message in failures(root)


@pytest.mark.parametrize(
    ("link", "message"),
    [
        ("[commands](reference/commands)", "by its `.md` file path"),
        ("[commands](reference/missing.md)", "points at no file"),
        ("[readme](../README.md)", "leaves `docs/`"),
        ("[commands](/docs/reference/commands.md)", "must be a relative path"),
        ("![shot](media/missing.png)", "points at no file"),
        ("![shot](../media/shot.png)", "leaves `docs/`"),
    ],
)
def test_fails_on_a_link(root: Path, link: str, message: str) -> None:
    edit_index(root, "[commands](reference/commands.md)", link)

    assert message in failures(root)


def test_passes_links_with_an_anchor_an_image_and_a_scheme(root: Path) -> None:
    write(root, "docs/media/shot.png", "png")
    edit_index(
        root,
        "[commands](reference/commands.md)",
        "[commands](reference/commands.md#commands) ![shot](media/shot.png) "
        "[top](#home) [mail](mailto:someone@example.com)",
    )

    assert check_docs(root) == []


@pytest.mark.parametrize(
    ("claim", "message"),
    [
        ("`uv run poe missing-task`", "`uv run poe missing-task` is not a task"),
        ("`docs/missing.md`", "`docs/missing.md` does not exist"),
        ("`app/missing/`", "`app/missing/` does not exist"),
        ("`MLFLOW_MISSING`", "`MLFLOW_MISSING` is not in .env.example"),
        ("`OTHER_KEY`", "`OTHER_KEY` is not in .env.example"),
        ("`SERVICE_URL`", "`SERVICE_URL` is not in .env.example"),
    ],
)
def test_fails_on_a_false_claim_in_inline_code(
    root: Path, claim: str, message: str
) -> None:
    edit_index(root, "`README.md`", claim)

    assert f"docs/index.md:9: {message}" in failures(root)


@pytest.mark.parametrize(
    "text",
    [
        "```\nuv run poe missing-task and docs/missing.md and OTHER_KEY\n```",
        "`docs/<name>.md` and `docs/**` and `docs/{page}.md`",
        "`.env` and `.venv/bin/python` and `mlartifacts/`",
        "`uv run poe <task>` and `uv run poe`",
        "docs/missing.md is plain text, and so is OTHER_KEY",
    ],
)
def test_passes_what_is_not_a_claim(root: Path, text: str) -> None:
    edit_index(root, "Read `README.md`.", f"Read `README.md`.\n\n{text}\n")

    assert check_docs(root) == []


def test_fails_when_a_covers_entry_matches_nothing(root: Path) -> None:
    edit_index(root, "  - README.md", "  - README.md\n  - src/**")

    assert "`covers` entry `src/**` matches no file" in failures(root)


def test_a_draft_page_may_cover_a_file_that_does_not_exist(root: Path) -> None:
    edit_index(root, "  - README.md", "  - README.md\n  - src/**")
    with (root / "docs/index.md").open("a", encoding="utf-8") as page:
        page.write("\n:::warning[Draft]\n\nNot confirmed.\n\n:::\n")

    assert check_docs(root) == []


def test_a_draft_note_inside_a_code_block_does_not_exempt_a_page(root: Path) -> None:
    edit_index(root, "  - README.md", "  - README.md\n  - src/**")
    with (root / "docs/index.md").open("a", encoding="utf-8") as page:
        page.write("\n```\n:::warning[Draft]\n```\n")

    assert "`covers` entry `src/**` matches no file" in failures(root)


def second_workflow(**changes: str) -> str:
    entry = REGISTRY.replace('id = "install"', 'id = "start-over"')
    for old, new in changes.items():
        assert f'{old} = "' in entry
        start = entry.index(f'{old} = "')
        end = entry.index("\n", start)
        entry = f'{entry[:start]}{old} = "{new}"{entry[end:]}'
    return entry


@pytest.mark.parametrize(
    ("registry", "message"),
    [
        (REGISTRY + REGISTRY, "id `install` appears 2 times"),
        (REGISTRY.replace('"built"', '"done"'), "workflow `install`: `status`"),
        (REGISTRY.replace('"operator"', '"robot"'), "workflow `install`: `reader`"),
        (REGISTRY.replace('"run"', '"misc"'), "workflow `install`: `group`"),
        (REGISTRY.replace('"index.md"', '"gone.md"'), "page `gone.md` does not exist"),
        (
            REGISTRY.replace('"built"', '"documented"'),
            "lacks `workflow: install` in its front matter",
        ),
        (
            REGISTRY.replace('"built"', '"documented"').replace('"index.md"', '""'),
            "is `documented` and names no page",
        ),
    ],
)
def test_fails_on_an_invalid_registry(root: Path, registry: str, message: str) -> None:
    write(root, "docs/workflows.toml", registry)
    with contextlib.suppress(DocsError):
        write_pages(root)

    assert message in failures(root)


def test_fails_when_a_page_names_an_unregistered_workflow(root: Path) -> None:
    edit_index(root, "title: Home", "title: Home\nworkflow: sign-in")

    assert "`workflow: sign-in` is not an id in docs/workflows.toml" in failures(root)


def test_passes_a_documented_workflow_whose_page_names_it(root: Path) -> None:
    write(root, "docs/workflows.toml", REGISTRY.replace('"built"', '"documented"'))
    edit_index(root, "title: Home", "title: Home\nworkflow: install")
    write_pages(root)

    assert check_docs(root) == []


def test_fails_when_two_documented_workflows_share_a_page(root: Path) -> None:
    documented = REGISTRY.replace('"built"', '"documented"')
    write(
        root,
        "docs/workflows.toml",
        documented + second_workflow(status="documented"),
    )
    write_pages(root)

    assert "2 `documented` workflows name the page `index.md`" in failures(root)


def test_two_built_workflows_may_share_a_page(root: Path) -> None:
    write(root, "docs/workflows.toml", REGISTRY + second_workflow())
    write_pages(root)

    assert check_docs(root) == []


def test_stops_outside_a_git_repository(tmp_path: Path) -> None:
    with pytest.raises(DocsError, match="need a Git repository"):
        read_repo_files(tmp_path)


def test_a_page_is_stale_when_a_covered_file_was_committed_later(root: Path) -> None:
    write(root, "README.md", "# Readme, changed\n")
    commit(root, 2_000, "README.md")

    assert stale_pages(root) == {INDEX_PAGE: ["README.md"]}


def test_a_page_committed_after_its_covered_file_is_not_stale(root: Path) -> None:
    write(root, "README.md", "# Readme, changed\n")
    commit(root, 2_000, "README.md")
    write(root, "docs/index.md", INDEX + "\nUpdated.\n")
    commit(root, 3_000, "docs/index.md")

    assert stale_pages(root) == {}


def test_a_page_is_stale_when_a_covered_file_has_uncommitted_changes(
    root: Path,
) -> None:
    write(root, "README.md", "# Readme, changed\n")

    assert stale_pages(root) == {INDEX_PAGE: ["README.md"]}


def test_a_page_with_uncommitted_changes_of_its_own_is_not_stale(root: Path) -> None:
    write(root, "README.md", "# Readme, changed\n")
    write(root, "docs/index.md", INDEX + "\nUpdated.\n")

    assert stale_pages(root) == {}


def test_a_new_covered_file_makes_its_page_stale(root: Path) -> None:
    edit_index(root, "  - README.md", "  - README.md\n  - app/**")
    commit(root, 2_000, "docs/index.md")
    write(root, "app/new.py", "")

    assert stale_pages(root) == {INDEX_PAGE: ["app/new.py"]}


def test_a_generated_page_is_never_stale(root: Path) -> None:
    write(root, "pyproject.toml", PYPROJECT + "\n")

    assert stale_pages(root) == {}


def test_the_hook_names_pages_that_cover_a_file_with_uncommitted_changes(
    root: Path,
) -> None:
    write(root, "README.md", "# Readme, changed\n")

    output = hook_output(root)

    assert output is not None
    message = json.loads(output)["systemMessage"]
    assert "docs/index.md" in message
    assert "/agent-kit:sync-docs" in message


def test_the_hook_is_silent_when_only_committed_files_are_newer(root: Path) -> None:
    write(root, "README.md", "# Readme, changed\n")
    commit(root, 2_000, "README.md")

    assert stale_pages(root) == {INDEX_PAGE: ["README.md"]}
    assert hook_output(root) is None


def test_the_hook_is_silent_in_a_clean_tree(root: Path) -> None:
    assert hook_output(root) is None


def test_parse_page_reads_scalars_lists_and_the_body_line() -> None:
    page = parse_page(INDEX_PAGE, INDEX)

    assert page.front == {
        "title": "Home",
        "audience": "everyone",
        "covers": ["README.md"],
    }
    assert page.body_line == 7
    assert page.body.startswith("# Home")


@pytest.mark.parametrize(
    "front",
    ["title Home", "  - orphan", "title: A\ntitle: B", "Title: Home"],
)
def test_parse_page_rejects_a_line_of_another_form(front: str) -> None:
    with pytest.raises(DocsError, match=r"docs/index\.md:\d+:"):
        parse_page(INDEX_PAGE, f"---\n{front}\n---\nbody\n")


def api_document(**changes: object) -> dict[str, object]:
    """A complete OpenAPI document with one route and one schema."""
    operation = {
        "summary": "Read a thing",
        "description": "Read one thing by its id.",
        "tags": ["things"],
        "parameters": [{"name": "id", "in": "path", "description": "The id."}],
        "responses": {"200": {"description": "The thing"}},
    }
    return {
        "paths": {"/v1/things/{id}": {"get": operation | changes}},
        "components": {
            "schemas": {
                "Thing": {"properties": {"id": {"description": "The thing's id."}}},
                "Kind": {"enum": ["a", "b"]},
            }
        },
    }


def test_a_complete_api_description_passes() -> None:
    assert check_api(api_document()) == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"summary": ""}, "GET /v1/things/{id} has no summary"),
        ({"description": None}, "GET /v1/things/{id} has no description"),
        ({"tags": []}, "GET /v1/things/{id} has no tags"),
        (
            {"parameters": [{"name": "id", "in": "path"}]},
            "parameter `id` has no description",
        ),
        ({"responses": {"404": {}}}, "response 404 has no description"),
    ],
)
def test_the_api_check_names_what_lacks_a_description(
    changes: dict[str, object], message: str
) -> None:
    problems = check_api(api_document(**changes))

    assert len(problems) == 1
    assert message in problems[0]
    assert problems[0].startswith("openapi.json: ")


def test_the_api_check_names_a_field_without_a_description() -> None:
    document = api_document()
    document["components"] = {"schemas": {"Thing": {"properties": {"id": {}}}}}

    assert check_api(document) == ["openapi.json: `Thing.id` has no description"]


def test_the_applications_api_description_is_complete() -> None:
    assert check_api(json.loads(api_description())) == []


def test_fails_when_the_committed_api_description_is_out_of_date(root: Path) -> None:
    current = json.dumps(api_document()) + "\n"
    write(root, "openapi.json", '{"paths": {}}\n')
    commit(root, 2_000)

    stale = check_docs(root, api=lambda: current)
    write(root, "openapi.json", current)
    commit(root, 3_000)

    assert stale == ["openapi.json: differs from what `uv run poe docs-gen` writes"]
    assert check_docs(root, api=lambda: current) == []
    assert check_docs(root) == []


def test_fails_when_the_api_description_lacks_a_summary(root: Path) -> None:
    incomplete = json.dumps(api_document(summary="")) + "\n"
    write(root, "openapi.json", incomplete)
    commit(root, 2_000)

    assert check_docs(root, api=lambda: incomplete) == [
        "openapi.json: GET /v1/things/{id} has no summary"
    ]
