import json
import socket
import threading
from pathlib import Path

import pytest

from ops import doctor


def test_can_bind_is_false_while_a_server_listens_and_true_after() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind((doctor.LOOPBACK, 0))
        server.listen()
        port = server.getsockname()[1]

        assert doctor.can_bind(port) is False

    assert doctor.can_bind(port) is True


def test_parse_compose_ps_reads_one_object_per_line() -> None:
    output = '{"Service": "postgres", "State": "running"}\n{"Service": "other", "State": "exited"}\n'

    assert doctor.parse_compose_ps(output) == [
        {"Service": "postgres", "State": "running"},
        {"Service": "other", "State": "exited"},
    ]


def test_parse_compose_ps_reads_an_array_and_empty_output() -> None:
    assert doctor.parse_compose_ps('[{"Service": "postgres", "State": "running"}]') == [
        {"Service": "postgres", "State": "running"}
    ]
    assert doctor.parse_compose_ps("  \n") == []


def test_database_port_held_by_another_process_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(doctor, "can_bind", lambda port: False)
    monkeypatch.setattr(doctor, "compose_service_running", lambda service: False)

    result = doctor.check_database_port()

    assert result.level is doctor.Level.FAIL
    assert result.fix is not None


def test_database_port_held_by_this_project_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(doctor, "can_bind", lambda port: False)
    monkeypatch.setattr(doctor, "compose_service_running", lambda service: True)

    assert doctor.check_database_port().level is doctor.Level.OK


def test_dev_port_held_by_its_own_server_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(doctor, "can_bind", lambda port: False)
    monkeypatch.setattr(doctor, "answers_as", lambda server: True)

    assert doctor.check_dev_port(doctor.DEV_SERVERS[0]).level is doctor.Level.OK


def test_dev_port_held_by_a_stranger_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(doctor, "can_bind", lambda port: False)
    monkeypatch.setattr(doctor, "answers_as", lambda server: False)

    assert doctor.check_dev_port(doctor.DEV_SERVERS[0]).level is doctor.Level.FAIL


def test_missing_claude_is_a_warning_not_a_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(
        json.dumps({"enabledPlugins": {"kit@catalog": True, "off@catalog": False}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)

    assert doctor.declared_plugins() == ["kit@catalog"]
    results = doctor.check_agent_kit()

    assert [result.level for result in results] == [doctor.Level.WARN]


def serve_once(reply: bytes) -> tuple[socket.socket, int]:
    """Listen on a free loopback port and answer every connection with ``reply``."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind((doctor.LOOPBACK, 0))
    server.listen()
    port = server.getsockname()[1]

    def answer() -> None:
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection:
                connection.recv(4096)
                connection.sendall(reply)

    threading.Thread(target=answer, daemon=True).start()
    return server, port


def http_reply(body: str) -> bytes:
    return (
        f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n{body}"
    ).encode()


def server_on(port: int, marker: str, *, exact: bool = True) -> doctor.DevServer:
    return doctor.DevServer(
        name="a test server",
        port=port,
        health_path="/health",
        marker=marker,
        exact=exact,
    )


def test_answers_as_recognises_the_exact_health_body() -> None:
    server, port = serve_once(http_reply("OK\n"))
    with server:
        assert doctor.answers_as(server_on(port, "OK")) is True


def test_answers_as_rejects_a_page_that_merely_contains_the_marker() -> None:
    server, port = serve_once(http_reply("<html>OK, welcome to something else</html>"))
    with server:
        assert doctor.answers_as(server_on(port, "OK")) is False


def test_answers_as_is_false_for_a_listener_that_does_not_speak_http() -> None:
    server, port = serve_once(b"SSH-2.0-OpenSSH_9.9\r\n")
    with server:
        assert doctor.answers_as(server_on(port, "OK")) is False


def test_answers_as_is_false_when_nothing_listens() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((doctor.LOOPBACK, 0))
        port = probe.getsockname()[1]

    assert doctor.answers_as(server_on(port, "OK")) is False


def test_answers_as_ignores_a_proxy_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.delenv("no_proxy", raising=False)
    server, port = serve_once(http_reply("OK"))
    with server:
        assert doctor.answers_as(server_on(port, "OK")) is True


def test_service_is_read_from_either_provider_shape() -> None:
    docker_compose = {"Service": "postgres", "State": "running"}
    podman_compose = {
        "Names": ["rag-postgres"],
        "State": "running",
        "Labels": {"com.docker.compose.service": "postgres"},
    }

    assert doctor.service_of(docker_compose) == "postgres"
    assert doctor.service_of(podman_compose) == "postgres"
    assert doctor.service_of({"State": "running"}) is None


def test_parse_compose_ps_skips_lines_that_are_not_json() -> None:
    output = 'a warning line\n{"Service": "postgres", "State": "running"}\n{broken\n'

    assert doctor.parse_compose_ps(output) == [
        {"Service": "postgres", "State": "running"}
    ]


def test_database_port_reports_when_compose_cannot_be_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(doctor, "can_bind", lambda port: False)
    monkeypatch.setattr(doctor, "compose_service_running", lambda service: None)

    result = doctor.check_database_port()

    assert result.level is doctor.Level.FAIL
    assert "could not say" in result.detail


def test_unlistable_plugins_are_a_warning_of_their_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(doctor, "declared_plugins", lambda: ["kit@catalog"])
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "/usr/bin/claude")
    monkeypatch.setattr(doctor, "enabled_plugins", lambda: None)

    results = doctor.check_agent_kit()

    assert [result.level for result in results] == [doctor.Level.WARN]
    assert "could not list" in results[0].detail


def test_declared_plugins_tolerates_an_unexpected_settings_shape(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{"enabledPlugins": ["not", "a", "mapping"]}', encoding="utf-8")
    monkeypatch.setattr(doctor, "ROOT", tmp_path)

    assert doctor.declared_plugins() == []


def test_main_exits_one_when_a_check_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    failing = [doctor.CheckResult(level=doctor.Level.FAIL, detail="broken", fix="mend")]
    monkeypatch.setattr(doctor, "run_checks", lambda: failing)

    assert doctor.main() == 1


def test_main_exits_zero_on_warnings_only(monkeypatch: pytest.MonkeyPatch) -> None:
    warning = [doctor.CheckResult(level=doctor.Level.WARN, detail="optional")]
    monkeypatch.setattr(doctor, "run_checks", lambda: warning)

    assert doctor.main() == 0
