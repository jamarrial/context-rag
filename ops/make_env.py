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
    r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", re.MULTILINE
)


class EnvResult(BaseModel):
    """What ``make_env`` did."""

    created: bool
    missing: list[str]


def variable_names(text: str) -> list[str]:
    """List the variable names assigned in env-file text, in file order."""
    return _ASSIGNMENT.findall(text)


def render(template: str, password: str) -> str:
    """Fill every password placeholder in the template with the same password."""
    return template.replace(PLACEHOLDER, password)


def make_env(root: Path) -> EnvResult:
    """Create ``root/.env`` if it is absent; otherwise report what it lacks.

    Returns:
        Whether the file was created, and the names that ``.env.example``
        defines and an existing ``.env`` does not. Values are never returned.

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

    if target.exists():
        present = set(variable_names(target.read_text(encoding="utf-8")))
        missing = [name for name in variable_names(template) if name not in present]
        return EnvResult(created=False, missing=missing)

    content = render(template, secrets.token_urlsafe(24))
    # O_EXCL makes the no-overwrite rule hold even if two runs race; 0o600
    # keeps the file private to this user.
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(content)
    return EnvResult(created=True, missing=[])


def _step() -> None:
    result = make_env(ROOT)
    if result.created:
        report("created  .env with a generated database password")
        report("next     paste your API key into .env")
    elif result.missing:
        report("kept     .env (never overwritten)")
        report(
            f"missing  {', '.join(result.missing)}: copy these lines from .env.example"
        )
    else:
        report("ok       .env exists and has every variable")


def main() -> int:
    """Entry point for ``python -m ops.make_env``."""
    return run_step(_step)


if __name__ == "__main__":
    raise SystemExit(main())
