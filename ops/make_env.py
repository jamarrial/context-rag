"""Create ``.env`` from ``.env.example`` with one generated database password.

An existing ``.env`` is never overwritten: PostgreSQL applies its password
only when the data volume is first created, so a new password would lock the
existing volume out. Run as ``uv run poe env``.
"""

import os
import re
import secrets
from pathlib import Path

from pydantic import BaseModel

from ops._shared import ROOT, SetupError, report, run_step

PLACEHOLDER = "__DB_PASSWORD__"
_ASSIGNMENT = re.compile(
    r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=(.*)$", re.MULTILINE
)


class EnvResult(BaseModel):
    """What ``make_env`` did. It holds variable names and never their values."""

    created: bool
    missing: list[str]
    unfilled: list[str]
    blocking: list[str]


def assignments(text: str) -> list[tuple[str, str]]:
    """List the ``(name, value)`` pairs assigned in env-file text, in file order."""
    return _ASSIGNMENT.findall(text)


def variable_names(text: str) -> list[str]:
    """List the variable names assigned in env-file text, in file order."""
    return [name for name, _ in assignments(text)]


def render(template: str, password: str) -> str:
    """Fill every password placeholder in the template with the same password."""
    return template.replace(PLACEHOLDER, password)


def _inspect(template: str, existing: str) -> EnvResult:
    present = assignments(existing)
    names = {name for name, _ in present}
    missing = [name for name in variable_names(template) if name not in names]
    unfilled = [name for name, value in present if PLACEHOLDER in value]
    generated = [name for name, value in assignments(template) if PLACEHOLDER in value]
    return EnvResult(
        created=False,
        missing=missing,
        unfilled=unfilled,
        blocking=[name for name in generated if name in missing or name in unfilled],
    )


def _private_opener(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


def make_env(root: Path) -> EnvResult:
    """Create ``root/.env`` if it is absent; otherwise report what it lacks.

    Returns:
        Whether the file was created, the names that ``.env.example`` defines
        and an existing ``.env`` does not, the names whose value still holds
        the password placeholder, and which of those the database cannot
        start without.

    Raises:
        SetupError: ``.env.example`` is missing.
    """
    example = root / ".env.example"
    target = root / ".env"
    if not example.is_file():
        raise SetupError(
            ".env.example is missing. Restore it with `git restore .env.example`."
        )
    template = example.read_text(encoding="utf-8")

    if not target.exists():
        content = render(template, secrets.token_urlsafe(24))
        try:
            # Mode "x" refuses to overwrite even if two runs race, and the
            # opener keeps the file private to this user from its first byte.
            with open(target, "x", encoding="utf-8", opener=_private_opener) as file:
                file.write(content)
        except FileExistsError:
            pass
        else:
            return EnvResult(created=True, missing=[], unfilled=[], blocking=[])

    return _inspect(template, target.read_text(encoding="utf-8"))


def _step() -> None:
    result = make_env(ROOT)
    if result.created:
        report("created  .env with a generated database password")
        report("next     paste your API key into .env")
        return
    if not (result.missing or result.unfilled):
        report("ok       .env exists and has every variable")
        return
    report("kept     .env (never overwritten)")
    if result.missing:
        report(f"missing  {', '.join(result.missing)}: copy from .env.example")
    if result.unfilled:
        report(f"unfilled {', '.join(result.unfilled)}")
    report(
        f"note     wherever a line says {PLACEHOLDER}, put the database password "
        "that .env already uses"
    )
    if result.blocking:
        raise SetupError(
            f".env has no usable value for {', '.join(result.blocking)}, and the "
            "database cannot start without it. Complete .env as noted above, or "
            "start clean with `uv run poe reset --env` and `uv run poe bootstrap`."
        )


def main() -> int:
    """Entry point for ``python -m ops.make_env``."""
    return run_step(_step)


if __name__ == "__main__":
    raise SystemExit(main())
