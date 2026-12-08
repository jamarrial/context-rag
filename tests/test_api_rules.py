"""The API's design rules are where an assistant and a reviewer find them."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / ".claude" / "rules" / "api.md"
BRIEF = ROOT / "CLAUDE.md"

# One entry for each rule of the book the API applies: the chapter it comes
# from, and the words the rule file must use for it.
APPLIED = [
    ("3", "camelCase"),
    ("3", "`createTime`"),
    ("3", "No abbreviations"),
    ("5", "UPPER_SNAKE_CASE"),
    ("16", "`type`"),
    ("25", "boolean `deleted`"),
    ("25", ":undelete"),
    ("10", "`id`, `done`, `result` and `metadata`"),
    ("10", "/v1/operations/{operation}"),
    ("12", "/profile"),
    ("21", "`maxPageSize`"),
    ("6", "never changes"),
]


def _front_matter(text: str) -> str:
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert match, "the rule file has no front matter"
    return match.group(1)


def _section(text: str, chapter: str) -> str:
    """Return the sections whose heading names the chapter."""
    parts = re.split(r"^## ", text, flags=re.MULTILINE)[1:]
    found = [
        part
        for part in parts
        if re.search(rf"\b{chapter}\b", part.splitlines()[0].partition("(")[2])
    ]
    assert found, f"no section of the rule file names chapter {chapter}"
    return "\n".join(found)


def test_the_rule_file_loads_for_the_api_code() -> None:
    front_matter = _front_matter(RULES.read_text())

    assert "paths:" in front_matter
    for path in ("app/api/**/*.py", "app/domain/**/*.py", "app/services/**/*.py"):
        assert f'"{path}"' in front_matter


@pytest.mark.parametrize(("chapter", "words"), APPLIED)
def test_the_rule_file_has_each_rule_the_api_applies(chapter: str, words: str) -> None:
    assert words in _section(RULES.read_text(), chapter)


def test_the_brief_names_the_rule_file_in_its_profile() -> None:
    profile = BRIEF.read_text().partition("## Project profile")[2].partition("## ")[0]

    lines = [line for line in profile.splitlines() if line.startswith("- API:")]
    assert len(lines) == 1
    assert "API Design Patterns" in lines[0]
    assert "`.claude/rules/api.md`" in lines[0]
