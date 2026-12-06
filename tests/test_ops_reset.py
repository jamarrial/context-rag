from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path

import pytest
from huggingface_hub.errors import CacheNotFound

from ops import reset
from ops._shared import SetupError
from ops.reset import ResetOptions, plan_reset

MODELS = ["org/embedder", "org/reranker"]
FLAG_COMBINATIONS = list(product([False, True], repeat=4))


@pytest.mark.parametrize(("data", "everything", "env", "models"), FLAG_COMBINATIONS)
def test_plan_follows_the_level_rules(
    data: bool, everything: bool, env: bool, models: bool
) -> None:
    options = ResetOptions(data=data, everything=everything, env=env, models=models)

    plan = plan_reset(options, MODELS)

    removes_data = data or everything or env
    assert plan.volume is removes_data
    assert ("mlartifacts" in plan.paths) is removes_data
    assert ("var" in plan.paths) is removes_data
    assert (".env" in plan.paths) is env
    assert plan.venv is everything
    assert plan.bytecode is everything
    assert (".pytest_cache" in plan.paths) is everything
    assert plan.model_repos == (tuple(MODELS) if models else ())
    assert plan.needs_confirmation is (removes_data or models)


def test_env_is_never_deleted_without_the_volume() -> None:
    plan = plan_reset(ResetOptions(env=True), MODELS)

    assert ".env" in plan.paths
    assert plan.volume is True


def test_default_level_removes_only_the_container_and_does_not_ask() -> None:
    plan = plan_reset(ResetOptions(), MODELS)

    assert plan.paths == ()
    assert plan.volume is False
    assert reset.confirmed(plan, ResetOptions(), interactive=False) is True


@dataclass
class Recorder:
    down_calls: list[bool] = field(default_factory=list)
    purged: list[list[str]] = field(default_factory=list)

    def down(self, *, volumes: bool) -> None:
        self.down_calls.append(volumes)

    def purge(self, repo_ids: Sequence[str]) -> list[str]:
        self.purged.append(list(repo_ids))
        return list(repo_ids)


def populate(root: Path) -> list[Path]:
    """Create setup state and files that reset must never touch. Returns the latter."""
    for relative in (
        ".env",
        "mlartifacts/1/trace.json",
        "var/blobs/ab/abcdef",
        ".venv/bin/python",
        ".pytest_cache/v/x",
        ".ruff_cache/x",
        ".mypy_cache/x",
        "__pycache__/main.cpython-313.pyc",
        "app/__pycache__/settings.cpython-313.pyc",
        "app/llm/__pycache__/catalog.cpython-313.pyc",
    ):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    keep = [
        root / "app/settings.py",
        root / "pyproject.toml",
        root / ".env.example",
        root / ".git/config",
        root / ".idea/workspace.xml",
        root / ".claude/settings.local.json",
        root / "test_main.http",
        root / "uploads-elsewhere/ab/abcdef",
        root / "notes/__pycache__/outside_source_folders.pyc",
    ]
    for path in keep:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("keep", encoding="utf-8")
    return keep


def test_full_reset_removes_setup_state_and_nothing_else(tmp_path: Path) -> None:
    keep = populate(tmp_path)
    recorder = Recorder()
    plan = plan_reset(ResetOptions(everything=True, env=True, models=True), MODELS)

    reset.execute(plan, tmp_path, down=recorder.down, purge=recorder.purge)

    for gone in (
        ".env",
        "mlartifacts",
        "var",
        ".venv",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "__pycache__",
        "app/__pycache__",
        "app/llm/__pycache__",
    ):
        assert not (tmp_path / gone).exists(), gone
    for path in keep:
        assert path.read_text(encoding="utf-8") == "keep", path
    assert recorder.down_calls == [True]
    assert recorder.purged == [MODELS]


def test_data_level_keeps_env_venv_and_models(tmp_path: Path) -> None:
    populate(tmp_path)
    recorder = Recorder()
    plan = plan_reset(ResetOptions(data=True), MODELS)

    reset.execute(plan, tmp_path, down=recorder.down, purge=recorder.purge)

    assert not (tmp_path / "mlartifacts").exists()
    assert not (tmp_path / "var").exists()
    assert (tmp_path / ".env").exists()
    assert (tmp_path / ".venv/bin/python").exists()
    assert (tmp_path / "app/__pycache__").exists()
    assert recorder.down_calls == [True]
    assert recorder.purged == []


def test_data_level_removes_uploads_from_var_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    populate(tmp_path)
    recorder = Recorder()
    plan = plan_reset(ResetOptions(data=True), MODELS)

    reset.execute(plan, tmp_path, down=recorder.down, purge=recorder.purge)

    assert "var/: every uploaded file" in reset.describe(plan)
    assert not (tmp_path / "var").exists()
    assert (tmp_path / "uploads-elsewhere/ab/abcdef").exists()
    assert "BLOB_DIR" in capsys.readouterr().out


def test_reset_twice_is_not_an_error(tmp_path: Path) -> None:
    populate(tmp_path)
    recorder = Recorder()
    plan = plan_reset(ResetOptions(everything=True, env=True), MODELS)

    reset.execute(plan, tmp_path, down=recorder.down, purge=recorder.purge)
    reset.execute(plan, tmp_path, down=recorder.down, purge=recorder.purge)

    assert recorder.down_calls == [True, True]


def test_a_symlinked_path_is_unlinked_and_its_target_survives(tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "precious.txt").write_text("keep", encoding="utf-8")
    root = tmp_path / "repo"
    root.mkdir()
    (root / "mlartifacts").symlink_to(outside, target_is_directory=True)

    assert reset.remove_path(root, "mlartifacts") is True

    assert not (root / "mlartifacts").exists()
    assert (outside / "precious.txt").read_text(encoding="utf-8") == "keep"


def test_remove_path_refuses_anything_below_the_top_level(tmp_path: Path) -> None:
    with pytest.raises(SetupError, match="not a top-level path"):
        reset.remove_path(tmp_path, "app/settings.py")
    with pytest.raises(SetupError, match="not a top-level path"):
        reset.remove_path(tmp_path, "../outside")


def test_confirmation_accepts_only_yes() -> None:
    plan = plan_reset(ResetOptions(data=True), MODELS)
    options = ResetOptions(data=True)

    assert reset.confirmed(plan, options, ask=lambda _: " YES ", interactive=True)
    assert not reset.confirmed(plan, options, ask=lambda _: "y", interactive=True)
    assert not reset.confirmed(plan, options, ask=lambda _: "", interactive=True)


def test_yes_flag_skips_the_question() -> None:
    plan = plan_reset(ResetOptions(data=True, yes=True), MODELS)

    def never_ask(_: str) -> str:
        raise AssertionError("asked despite --yes")

    assert reset.confirmed(
        plan, ResetOptions(data=True, yes=True), ask=never_ask, interactive=False
    )


def test_deleting_data_without_a_terminal_needs_the_yes_flag() -> None:
    plan = plan_reset(ResetOptions(data=True), MODELS)

    with pytest.raises(SetupError, match="--yes"):
        reset.confirmed(plan, ResetOptions(data=True), interactive=False)


def test_parse_options_maps_the_flags() -> None:
    options = reset.parse_options(["--all", "--env", "--yes"])

    assert options == ResetOptions(everything=True, env=True, yes=True)
    assert reset.parse_options([]) == ResetOptions()


@dataclass(frozen=True)
class FakeRevision:
    commit_hash: str


@dataclass(frozen=True)
class FakeRepo:
    repo_id: str
    repo_type: str
    revisions: frozenset[FakeRevision]


@dataclass
class FakeStrategy:
    executed: list[tuple[str, ...]]
    hashes: tuple[str, ...]

    def execute(self) -> None:
        self.executed.append(self.hashes)


@dataclass
class FakeCache:
    repos: frozenset[FakeRepo]
    executed: list[tuple[str, ...]] = field(default_factory=list)

    def delete_revisions(self, *hashes: str) -> FakeStrategy:
        return FakeStrategy(self.executed, hashes)


def test_purge_deletes_every_revision_of_the_named_models_only() -> None:
    cache = FakeCache(
        repos=frozenset(
            {
                FakeRepo(
                    "org/embedder",
                    "model",
                    frozenset({FakeRevision("aaa"), FakeRevision("bbb")}),
                ),
                FakeRepo("org/other", "model", frozenset({FakeRevision("ccc")})),
                FakeRepo("org/reranker", "dataset", frozenset({FakeRevision("ddd")})),
            }
        )
    )

    purged = reset.purge_models(MODELS, scan=lambda: cache)

    assert purged == ["org/embedder"]
    assert [sorted(hashes) for hashes in cache.executed] == [["aaa", "bbb"]]


def test_purge_is_a_no_op_when_nothing_matches_or_no_cache_exists() -> None:
    empty = FakeCache(repos=frozenset())

    def no_cache() -> object:
        raise CacheNotFound("no cache", cache_dir="/nowhere")

    assert reset.purge_models(MODELS, scan=lambda: empty) == []
    assert empty.executed == []
    assert reset.purge_models(MODELS, scan=no_cache) == []
