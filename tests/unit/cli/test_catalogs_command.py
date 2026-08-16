"""``scooterflasher catalogs`` needs no hardware; exercised fully via CliRunner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from click.testing import CliRunner

from scooterflasher.cli.main import cli


def _write_local_catalog(directory: Path, artifact_id: str, data: bytes) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "fw.bin").write_bytes(data)
    index = {
        "artifacts": [
            {
                "artifact_id": artifact_id,
                "version": "1.0.0",
                "compatible_model_ids": ["ninebot-g2"],
                "compatible_target_ids": ["ninebot-g2-esc"],
                "region_kind": "firmware",
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "license": "unknown",
                "support_status": "experimental",
                "file": "fw.bin",
            }
        ]
    }
    (directory / "catalog.json").write_text(json.dumps(index))


def _write_settings_with_local_source(config_dir: Path, local_dir: Path) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    settings = {
        "schema_version": 1,
        "catalog_sources": [
            {"name": "builtin", "kind": "builtin", "location": "", "priority": 0, "enabled": True},
            {
                "name": "mine",
                "kind": "local",
                "location": str(local_dir),
                "priority": 10,
                "enabled": True,
            },
        ],
        "default_adapter": "auto",
        "default_gpio_chip": 0,
        "default_gpio_swdio": 22,
        "default_gpio_swclk": 23,
        "default_clock_khz": None,
    }
    (config_dir / "settings.json").write_text(json.dumps(settings))


def test_catalogs_list_builtin_only_is_empty(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["--json", "catalogs", "list"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["artifacts"] == []
    assert payload["conflicts"] == []


def test_catalogs_list_with_local_source(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    local_dir = tmp_path / "my-firmware"
    _write_local_catalog(local_dir, "my-fw-1.0.0", b"\x01" * 32)
    _write_settings_with_local_source(tmp_path / "config", local_dir)

    result = CliRunner().invoke(cli, ["--json", "catalogs", "list"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    ids = {a["artifact_id"] for a in payload["artifacts"]}
    assert "my-fw-1.0.0" in ids
    assert next(a for a in payload["artifacts"] if a["artifact_id"] == "my-fw-1.0.0")["available"]


def test_catalogs_validate_ok(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "validate"])
    assert result.exit_code == 0
    assert "OK" in result.output


def test_catalogs_update_unknown_source_fails_clearly(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "update", "not-a-real-source"])
    assert result.exit_code != 0
    assert "no remote catalog source" in result.output


def test_catalogs_list_text_output(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "list"])
    assert result.exit_code == 0
    assert "sources" in result.output
    assert "builtin" in result.output


def test_catalogs_list_shows_mirror_labels(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    local_dir = tmp_path / "my-firmware"
    local_dir.mkdir(parents=True)
    data = b"\x01" * 16
    index = {
        "artifacts": [
            {
                "artifact_id": "remote-fw-1.0.0",
                "version": "1.0.0",
                "compatible_model_ids": ["ninebot-g2"],
                "compatible_target_ids": ["ninebot-g2-esc"],
                "region_kind": "firmware",
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "license": "unknown",
                "support_status": "experimental",
                "mirrors": ["https://github.com/scooterhacking/firmware/raw/main/x.bin"],
            }
        ]
    }
    (local_dir / "catalog.json").write_text(json.dumps(index))
    _write_settings_with_local_source(tmp_path / "config", local_dir)

    result = CliRunner().invoke(cli, ["catalogs", "list"])
    assert result.exit_code == 0
    assert "Github.com (scooterhacking/firmware)" in result.output


def test_catalogs_download_unknown_artifact_fails_clearly(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "download", "not-a-real-artifact"])
    assert result.exit_code != 0
    assert "unknown artifact_id" in result.output


def test_catalogs_download_local_artifact_returns_local_path(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    local_dir = tmp_path / "my-firmware"
    _write_local_catalog(local_dir, "my-fw-1.0.0", b"\x01" * 32)
    _write_settings_with_local_source(tmp_path / "config", local_dir)

    result = CliRunner().invoke(cli, ["--json", "catalogs", "download", "my-fw-1.0.0"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["path"] == str(local_dir / "fw.bin")
