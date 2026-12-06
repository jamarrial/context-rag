import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"

# What each package under app/ may import from app/. `CLAUDE.md` gives the
# order: api -> services -> db, retrieval, llm. Graphs call services.
ALLOWED = {
    "api": {"api", "services", "domain"},
    "services": {"services", "db", "retrieval", "llm", "tracing", "domain", "settings"},
    "db": {"db", "domain", "settings"},
    "retrieval": {"retrieval", "domain"},
    "llm": {"llm", "tracing", "domain", "settings"},
    "tracing": {"tracing", "settings"},
    "graphs": {"graphs", "services", "domain"},
    "domain": {"domain"},
    "settings": set(),
}
# Libraries that call a language model. Only app/llm may import them.
PROVIDERS = {"pydantic_ai", "anthropic", "openai", "google", "langchain_anthropic"}


def package_of(path: Path) -> str:
    relative = path.relative_to(APP)
    return relative.parts[0] if len(relative.parts) > 1 else relative.stem


def imported_modules(path: Path) -> list[str]:
    modules: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.append(node.module)
            modules.extend(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


FILES = sorted(path for path in APP.rglob("*.py") if path.name != "__init__.py")


def test_every_package_under_app_has_a_rule() -> None:
    assert {package_of(path) for path in FILES} <= set(ALLOWED)


@pytest.mark.parametrize("path", FILES, ids=lambda path: str(path.relative_to(ROOT)))
def test_a_file_imports_only_from_the_layers_below_it(path: Path) -> None:
    package = package_of(path)
    crossings = sorted(
        {
            module
            for module in imported_modules(path)
            if module.startswith("app.")
            and module.split(".")[1] in ALLOWED
            and module.split(".")[1] not in ALLOWED[package]
        }
    )

    assert crossings == [], f"{package} may not import {crossings}"


@pytest.mark.parametrize("path", FILES, ids=lambda path: str(path.relative_to(ROOT)))
def test_only_app_llm_imports_a_model_provider(path: Path) -> None:
    if package_of(path) == "llm":
        return
    providers = sorted(
        {
            module.split(".")[0]
            for module in imported_modules(path)
            if module.split(".")[0] in PROVIDERS
        }
    )

    assert providers == []


def test_the_check_catches_a_router_that_reaches_past_the_services(
    tmp_path: Path,
) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text("from app.db.engine import session_factory\nimport pydantic_ai\n")

    modules = imported_modules(bad)

    assert "app.db.engine" in modules
    assert "db" not in ALLOWED["api"]
    assert "pydantic_ai" in {module.split(".")[0] for module in modules}
