"""Smoke tests for the CLI: every command must be reachable, and commands
that need a target must fail with a clear usage error rather than an
unrelated crash when required flags are missing."""

from __future__ import annotations

import json

from click.testing import CliRunner

from scooterflasher.cli.main import cli


def test_top_level_help_lists_all_workflows() -> None:
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    for command in (
        "doctor",
        "devices",
        "adapters",
        "probe",
        "backup",
        "plan",
        "flash",
        "verify",
        "restore",
        "catalogs",
    ):
        assert command in result.output


def test_doctor_runs_and_reports_python_version(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["doctor"])
    assert "python-version" in result.output


def test_doctor_json_output_is_valid_json(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["--json", "doctor"])
    payload = json.loads(result.output)
    assert "checks" in payload
    assert isinstance(payload["ok"], bool)


def test_hardware_commands_require_explicit_device_flag(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    for args in (["probe"], ["backup"], ["plan"], ["flash"], ["verify"], ["restore"]):
        result = CliRunner().invoke(cli, args)
        assert result.exit_code != 0, f"{args} unexpectedly succeeded"
        assert "--device" in result.output or "Missing option" in result.output


def test_offline_commands_succeed_without_any_hardware(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    for args in (["adapters", "list"], ["catalogs", "list"], ["catalogs", "validate"]):
        result = CliRunner().invoke(cli, args)
        assert result.exit_code == 0, f"{args} failed: {result.output}"
