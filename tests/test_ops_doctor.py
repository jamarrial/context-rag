import json
import socket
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

    assert doctor._parse_compose_ps(output) == [
        {"Service": "postgres", "State": "running"},
        {"Service": "other", "State": "exited"},
    ]


def test_parse_compose_ps_reads_an_array_and_empty_output() -> None:
    assert doctor._parse_compose_ps(
        '[{"Service": "postgres", "State": "running"}]'
    ) == [{"Service": "postgres", "State": "running"}]
    assert doctor._parse_compose_ps("  \n") == []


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
