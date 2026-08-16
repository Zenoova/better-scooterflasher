"""``scooterflasher plan`` needs no hardware at all, so it's fully covered
via CliRunner rather than just its underlying build_plan() unit tests."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner, Result

from scooterflasher.cli.main import cli


def _run(args: list[str], tmp_path: Path, monkeypatch) -> Result:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    return CliRunner().invoke(cli, args)


def test_plan_mass_erase_json(tmp_path: Path, monkeypatch) -> None:
    result = _run(
        ["--json", "plan", "--device", "ninebot-g2", "--mass-erase"], tmp_path, monkeypatch
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["model_id"] == "ninebot-g2"
    assert "mass_erase" in payload["confirmations_required"]
    assert any(item["action"] == "erase" for item in payload["items"])


def test_plan_write_local_file(tmp_path: Path, monkeypatch) -> None:
    fw_path = tmp_path / "fw.bin"
    fw_path.write_bytes(b"\x01" * 100)
    result = _run(
        [
            "--json",
            "plan",
            "--device",
            "ninebot-g2",
            "--write",
            f"firmware={fw_path}",
        ],
        tmp_path,
        monkeypatch,
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    write_items = [i for i in payload["items"] if i["action"] == "write"]
    assert write_items and write_items[0]["size_bytes"] == 100
    # a raw --write file is always unverified provenance
    assert any(
        c.startswith("unverified_artifact:local:") for c in payload["confirmations_required"]
    )


def test_plan_write_missing_file_fails_clearly(tmp_path: Path, monkeypatch) -> None:
    result = _run(
        ["plan", "--device", "ninebot-g2", "--write", "firmware=/no/such/file.bin"],
        tmp_path,
        monkeypatch,
    )
    assert result.exit_code != 0
    assert "no such file" in result.output.lower()


def test_plan_malformed_write_spec_fails_clearly(tmp_path: Path, monkeypatch) -> None:
    result = _run(
        ["plan", "--device", "ninebot-g2", "--write", "not-a-valid-spec"], tmp_path, monkeypatch
    )
    assert result.exit_code != 0
    assert "REGION=VALUE" in result.output or "REGION=PATH" in result.output


def test_plan_unknown_device_fails_clearly(tmp_path: Path, monkeypatch) -> None:
    result = _run(["plan", "--device", "not-a-real-model"], tmp_path, monkeypatch)
    assert result.exit_code != 0
    assert "devices list" in result.output


def test_plan_unknown_region_fails_before_any_hardware(tmp_path: Path, monkeypatch) -> None:
    fw_path = tmp_path / "fw.bin"
    fw_path.write_bytes(b"\x01")
    result = _run(
        ["plan", "--device", "ninebot-g2", "--write", f"does-not-exist={fw_path}"],
        tmp_path,
        monkeypatch,
    )
    assert result.exit_code != 0
    assert "no region named" in result.output


def test_plan_serial_activation_mileage_flags(tmp_path: Path, monkeypatch) -> None:
    result = _run(
        [
            "--json",
            "plan",
            "--device",
            "ninebot-g2",
            "--serial-number",
            "N4GSD0000C0001",
            "--activation",
            "true",
            "--mileage-km",
            "12.5",
        ],
        tmp_path,
        monkeypatch,
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert "serial_number_change" in payload["confirmations_required"]
    assert "activation_state_change" in payload["confirmations_required"]
    assert "mileage_change" in payload["confirmations_required"]


def test_plan_text_output_lists_items(tmp_path: Path, monkeypatch) -> None:
    result = _run(["plan", "--device", "ninebot-g2", "--mass-erase"], tmp_path, monkeypatch)
    assert result.exit_code == 0
    assert "items:" in result.output
    assert "erase" in result.output
