import stat
from pathlib import Path

import pytest

from ops import make_env as make_env_module
from ops._shared import SetupError
from ops.make_env import PLACEHOLDER, make_env, variable_names

TEMPLATE = f"""# A comment line
POSTGRES_PASSWORD={PLACEHOLDER}
DATABASE_URL=postgresql+psycopg://postgres:{PLACEHOLDER}@127.0.0.1:5432/rag
MLFLOW_BACKEND_STORE_URI=postgresql://postgres:{PLACEHOLDER}@127.0.0.1:5432/mlflow
ANTHROPIC_API_KEY=
"""


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / ".env.example").write_text(TEMPLATE, encoding="utf-8")
    return tmp_path


def read_values(path: Path) -> dict[str, str]:
    pairs = (
        line.split("=", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.startswith("#")
    )
    return {name: value for name, value in pairs}


def test_creates_env_with_one_password_in_every_database_value(root: Path) -> None:
    result = make_env(root)

    values = read_values(root / ".env")
    password = values["POSTGRES_PASSWORD"]
    assert result.created is True
    assert result.missing == []
    assert len(password) >= 24
    assert PLACEHOLDER not in (root / ".env").read_text(encoding="utf-8")
    assert f":{password}@" in values["DATABASE_URL"]
    assert f":{password}@" in values["MLFLOW_BACKEND_STORE_URI"]
    assert values["ANTHROPIC_API_KEY"] == ""


def test_generated_password_needs_no_url_escaping(root: Path) -> None:
    make_env(root)

    password = read_values(root / ".env")["POSTGRES_PASSWORD"]
    assert password.replace("-", "").replace("_", "").isalnum()


def test_created_env_is_private_to_the_user(root: Path) -> None:
    make_env(root)

    mode = stat.S_IMODE((root / ".env").stat().st_mode)
    assert mode == 0o600


def test_never_overwrites_an_existing_env(root: Path) -> None:
    make_env(root)
    before = (root / ".env").read_text(encoding="utf-8")

    result = make_env(root)

    assert result.created is False
    assert result.missing == []
    assert (root / ".env").read_text(encoding="utf-8") == before


def test_reports_missing_names_and_never_values(root: Path) -> None:
    existing = "DATABASE_URL=postgresql+psycopg://postgres:hunter2@localhost:5432/rag\n"
    (root / ".env").write_text(existing, encoding="utf-8")

    result = make_env(root)

    assert result.created is False
    assert result.missing == [
        "POSTGRES_PASSWORD",
        "MLFLOW_BACKEND_STORE_URI",
        "ANTHROPIC_API_KEY",
    ]
    assert "hunter2" not in result.model_dump_json()
    assert (root / ".env").read_text(encoding="utf-8") == existing


def test_stops_when_the_example_is_missing(tmp_path: Path) -> None:
    with pytest.raises(SetupError, match=r"\.env\.example is missing"):
        make_env(tmp_path)


def test_variable_names_ignores_comments_and_accepts_export() -> None:
    text = "# NOT_A_NAME=1\nexport FIRST=1\n  SECOND = 2\n\nTHIRD=\n"

    assert variable_names(text) == ["FIRST", "SECOND", "THIRD"]


def test_a_pasted_placeholder_is_reported_as_unfilled(root: Path) -> None:
    (root / ".env").write_text(
        f"POSTGRES_PASSWORD={PLACEHOLDER}\nDATABASE_URL=postgresql+psycopg://postgres:real@h/rag\n",
        encoding="utf-8",
    )

    result = make_env(root)

    assert result.unfilled == ["POSTGRES_PASSWORD"]
    assert "POSTGRES_PASSWORD" in result.blocking


def test_missing_database_values_block_but_missing_api_keys_do_not(root: Path) -> None:
    (root / ".env").write_text(
        "DATABASE_URL=postgresql+psycopg://postgres:real@h/rag\n", encoding="utf-8"
    )

    result = make_env(root)

    assert result.blocking == ["POSTGRES_PASSWORD", "MLFLOW_BACKEND_STORE_URI"]
    assert "ANTHROPIC_API_KEY" in result.missing
    assert "ANTHROPIC_API_KEY" not in result.blocking


def test_step_stops_bootstrap_when_the_database_password_is_missing(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (root / ".env").write_text("ANTHROPIC_API_KEY=sk-test\n", encoding="utf-8")
    monkeypatch.setattr(make_env_module, "ROOT", root)

    assert make_env_module.main() == 1
    captured = capsys.readouterr()
    assert "POSTGRES_PASSWORD" in captured.err
    assert "sk-test" not in captured.out + captured.err


def test_step_succeeds_on_a_fresh_folder(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(make_env_module, "ROOT", root)

    assert make_env_module.main() == 0
    assert make_env_module.main() == 0
