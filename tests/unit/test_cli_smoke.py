"""Smoke tests for the CLI skeleton: every command must be reachable and
must never silently pretend success for something unimplemented."""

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


def test_unimplemented_commands_fail_loudly_not_silently() -> None:
    for args in (
        ["devices", "list"],
        ["adapters", "list"],
        ["probe"],
        ["backup"],
        ["plan"],
        ["flash"],
        ["verify"],
        ["restore"],
        ["catalogs", "list"],
    ):
        result = CliRunner().invoke(cli, args)
        assert result.exit_code != 0, f"{args} unexpectedly succeeded"
        assert "not implemented" in result.output
