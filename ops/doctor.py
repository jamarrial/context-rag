"""Check that this machine can run the project. Read-only, so always safe.

Confirms Podman and a Compose provider work and that the project's ports are
free or already held by this project. The Claude Code checks only warn,
because the application runs without the agent kit. Run as ``uv run poe doctor``.
"""

import json
import shutil
import socket
import sys
import urllib.error
import urllib.request
from enum import StrEnum

from pydantic import BaseModel

from ops._shared import ROOT, SetupError, report, run_command

LOOPBACK = "127.0.0.1"
DATABASE_PORT = 5432
COMPOSE_SERVICE = "postgres"
COMMAND_TIMEOUT_S = 30.0
PROBE_TIMEOUT_S = 2.0


class Level(StrEnum):
    """How much a check result matters."""

    OK = "ok"
    WARN = "WARN"
    FAIL = "FAIL"


class CheckResult(BaseModel):
    """The outcome of one check, with the fix when it did not pass."""

    level: Level
    detail: str
    fix: str | None = None


class DevServer(BaseModel):
    """A development server, the port it uses and how to recognise it."""

    name: str
    port: int
    health_path: str
    marker: str


DEV_SERVERS = (
    DevServer(name="MLflow", port=5000, health_path="/health", marker="OK"),
    DevServer(
        name="the API", port=8000, health_path="/openapi.json", marker='"openapi"'
    ),
    DevServer(
        name="the Streamlit client",
        port=8501,
        health_path="/_stcore/health",
        marker="ok",
    ),
)


def can_bind(port: int) -> bool:
    """Say whether a server could listen on the loopback address at ``port``.

    This binds the way a server does, which is stricter and more accurate than
    connecting: on macOS, AirPlay Receiver answers on port 5000 on every
    interface, yet a server can still bind the loopback address beside it.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if sys.platform != "win32":
            # On Windows this option would let the bind succeed over a live listener.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((LOOPBACK, port))
        except OSError:
            return False
        return True


def answers_as(server: DevServer) -> bool:
    """Say whether whatever holds the server's port responds like that server."""
    url = f"http://{LOOPBACK}:{server.port}{server.health_path}"
    try:
        with urllib.request.urlopen(url, timeout=PROBE_TIMEOUT_S) as response:
            body = response.read(4096).decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError):
        return False
    return server.marker in body


def compose_service_running(service: str) -> bool:
    """Say whether this project's Compose file has ``service`` running."""
    try:
        result = run_command(
            ["podman", "compose", "ps", "--format", "json"], timeout_s=COMMAND_TIMEOUT_S
        )
    except SetupError:
        return False
    if result.returncode != 0:
        return False
    return any(
        entry.get("Service") == service and entry.get("State") == "running"
        for entry in _parse_compose_ps(result.stdout)
    )


def _parse_compose_ps(output: str) -> list[dict[str, object]]:
    """Read ``compose ps`` JSON, which is one array or one object per line."""
    text = output.strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = [
            json.loads(line)
            for line in text.splitlines()
            if line.strip().startswith("{")
        ]
    entries = parsed if isinstance(parsed, list) else [parsed]
    return [entry for entry in entries if isinstance(entry, dict)]


def check_toolchain() -> list[CheckResult]:
    """Check Podman, its machine and its Compose provider, stopping at the first failure."""
    if shutil.which("podman") is None:
        return [
            CheckResult(
                level=Level.FAIL,
                detail="podman is not on the PATH",
                fix="Install Podman Desktop, then open a new terminal.",
            )
        ]
    results = [CheckResult(level=Level.OK, detail="podman is installed")]
    steps = (
        (
            ["podman", "info"],
            "the Podman machine is running",
            "Run `podman machine start`.",
        ),
        (
            ["podman", "compose", "version"],
            "a Compose provider is available",
            "Install a Compose provider: `docker-compose` or `podman-compose`.",
        ),
    )
    for args, passed, fix in steps:
        try:
            succeeded = run_command(args, timeout_s=COMMAND_TIMEOUT_S).returncode == 0
        except SetupError:
            succeeded = False
        if not succeeded:
            results.append(
                CheckResult(
                    level=Level.FAIL, detail=f"`{' '.join(args)}` failed", fix=fix
                )
            )
            break
        results.append(CheckResult(level=Level.OK, detail=passed))
    return results


def check_database_port() -> CheckResult:
    """Check that port 5432 is free or held by this project's database."""
    if can_bind(DATABASE_PORT):
        return CheckResult(level=Level.OK, detail=f"port {DATABASE_PORT} is free")
    if compose_service_running(COMPOSE_SERVICE):
        return CheckResult(
            level=Level.OK,
            detail=f"port {DATABASE_PORT} is held by this project's database",
        )
    return CheckResult(
        level=Level.FAIL,
        detail=f"port {DATABASE_PORT} is held by something that is not this project's database",
        fix="Run `podman ps` to find the container, or stop the local PostgreSQL service.",
    )


def check_dev_port(server: DevServer) -> CheckResult:
    """Check that a development server's port is free or held by that server."""
    if can_bind(server.port):
        return CheckResult(level=Level.OK, detail=f"port {server.port} is free")
    if answers_as(server):
        return CheckResult(
            level=Level.OK, detail=f"port {server.port} is held by {server.name}"
        )
    fix = f"Stop the process that listens on {LOOPBACK}:{server.port}."
    if sys.platform == "darwin" and server.port == 5000:
        fix += " On macOS this can be AirPlay Receiver: System Settings, General, AirDrop & Handoff."
    return CheckResult(
        level=Level.FAIL,
        detail=f"port {server.port} is held by something that is not {server.name}",
        fix=fix,
    )


def declared_plugins() -> list[str]:
    """List the Claude Code plugins that the committed settings file enables."""
    settings_file = ROOT / ".claude" / "settings.json"
    try:
        settings = json.loads(settings_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    enabled = settings.get("enabledPlugins", {}) if isinstance(settings, dict) else {}
    return [name for name, is_enabled in enabled.items() if is_enabled]


def check_agent_kit() -> list[CheckResult]:
    """Check Claude Code and its declared plugins. A problem here is only a warning."""
    plugins = declared_plugins()
    if not plugins:
        return []
    if shutil.which("claude") is None:
        return [
            CheckResult(
                level=Level.WARN,
                detail="Claude Code is not installed, so the agent kit is unavailable",
                fix="Optional. The application runs without it.",
            )
        ]
    try:
        result = run_command(
            ["claude", "plugin", "list", "--json"], timeout_s=COMMAND_TIMEOUT_S
        )
        installed = json.loads(result.stdout) if result.returncode == 0 else []
    except (SetupError, json.JSONDecodeError):
        installed = []
    enabled = {
        entry.get("id")
        for entry in installed
        if isinstance(entry, dict) and entry.get("enabled") is True
    }
    return [
        CheckResult(level=Level.OK, detail=f"Claude Code plugin `{plugin}` is enabled")
        if plugin in enabled
        else CheckResult(
            level=Level.WARN,
            detail=f"Claude Code plugin `{plugin}` is not installed or not enabled",
            fix="Run `uv run poe kit`.",
        )
        for plugin in plugins
    ]


def run_checks() -> list[CheckResult]:
    """Run every check in order."""
    results = check_toolchain()
    toolchain_ok = all(result.level is Level.OK for result in results)
    if toolchain_ok:
        results.append(check_database_port())
    results.extend(check_dev_port(server) for server in DEV_SERVERS)
    results.extend(check_agent_kit())
    return results


def main() -> int:
    """Entry point for ``python -m ops.doctor``. Returns 1 when any check fails."""
    results = run_checks()
    for result in results:
        report(f"{result.level.value:<8} {result.detail}")
        if result.fix:
            report(f"{'fix':<8} {result.fix}")
    return 1 if any(result.level is Level.FAIL for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
