"""Tests for the ``scooterflasher devices`` command group."""

from __future__ import annotations

import json

from click.testing import CliRunner

from scooterflasher.cli.main import cli


def test_devices_list_text() -> None:
    result = CliRunner().invoke(cli, ["devices", "list"])
    assert result.exit_code == 0
    assert "xiaomi-m365" in result.output
    assert "ninebot-g2" in result.output


def test_devices_list_json() -> None:
    result = CliRunner().invoke(cli, ["--json", "devices", "list"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert len(payload["profiles"]) == 18
    model_ids = {p["model_id"] for p in payload["profiles"]}
    assert "xiaomi-m365" in model_ids


def test_devices_show_known_model() -> None:
    result = CliRunner().invoke(cli, ["devices", "show", "xiaomi-m365"])
    assert result.exit_code == 0
    assert "xiaomi-m365-ble" in result.output
    assert "0x0003c000" in result.output  # BLE bootloader region start


def test_devices_show_json_round_trips_addresses() -> None:
    result = CliRunner().invoke(cli, ["--json", "devices", "show", "xiaomi-pro-2"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    ble_target = next(t for t in payload["targets"] if t["id"].endswith("-ble"))
    firmware = next(r for r in ble_target["regions"] if r["name"] == "firmware")
    assert firmware["start"] == 0x1B000


def test_devices_show_unknown_model_fails_loudly() -> None:
    result = CliRunner().invoke(cli, ["devices", "show", "not-a-real-model"])
    assert result.exit_code != 0
    assert "not-a-real-model" in result.output


def test_devices_validate_ok() -> None:
    result = CliRunner().invoke(cli, ["devices", "validate"])
    assert result.exit_code == 0
    assert "18" in result.output
