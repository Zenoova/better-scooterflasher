"""``scooterflasher catalogs`` needs no hardware; exercised fully via CliRunner.

Points HOME's catalog cache at a temp dir but leaves the *bundled* catalog
(under src/scooterflasher/catalog/entries/, populated from
scooterhacking/firmware) alone, since there is no user-configurable
catalog source anymore. Tests here check structural properties of the
real bundled catalog rather than exact counts, which would be fragile as
more models are added; exact-count tests use an isolated fake
entries_root instead (see the tests further below).
"""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

import scooterflasher.cli.commands.catalogs as catalogs_module
from scooterflasher.catalog.service import CatalogService
from scooterflasher.cli.main import cli


def _write_model_yaml(entries_root: Path) -> None:
    entries_root.mkdir(parents=True, exist_ok=True)
    (entries_root / "m365.yaml").write_text(
        """
model_id: xiaomi-m365
name: Xiaomi Mi Electric Scooter (M365)
versions:
  - kind: drv
    version: "1.4.2"
    urls:
      - https://github.com/scooterhacking/firmware/raw/main/m365/drv-1.4.2.bin
"""
    )


def test_catalogs_list_bundled_catalog_has_valid_structure(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["--json", "catalogs", "list"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["models"] >= 0
    assert len(payload["entries"]) >= payload["models"]  # each model has >= 1 version
    for entry in payload["entries"]:
        assert entry["kind"] in ("drv", "ble", "bms")
        assert entry["model_id"]
        assert entry["version"]
        assert entry["mirrors"]


def test_catalogs_list_text_output(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "list"])
    assert result.exit_code == 0
    assert "models (" in result.output


def test_catalogs_validate_ok(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "validate"])
    assert result.exit_code == 0
    assert "OK" in result.output


def test_catalogs_download_unknown_model_fails_clearly(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "download", "not-a-real-model", "drv", "1.0.0"])
    assert result.exit_code != 0
    assert "no cataloged firmware" in result.output


def test_catalogs_download_invalid_kind_is_a_usage_error(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    result = CliRunner().invoke(cli, ["catalogs", "download", "xiaomi-m365", "not-a-kind", "1.0.0"])
    assert result.exit_code != 0
    assert "Invalid value" in result.output or "invalid choice" in result.output.lower()


def test_catalogs_list_shows_mirror_labels(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    entries_root = tmp_path / "entries"
    _write_model_yaml(entries_root)
    monkeypatch.setattr(
        catalogs_module,
        "build_catalog_service",
        lambda: CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root),
    )

    result = CliRunner().invoke(cli, ["catalogs", "list"])
    assert result.exit_code == 0
    assert "xiaomi-m365" in result.output
    assert "Github.com (scooterhacking/firmware)" in result.output


def test_catalogs_list_json_includes_entry_fields(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    entries_root = tmp_path / "entries"
    _write_model_yaml(entries_root)
    monkeypatch.setattr(
        catalogs_module,
        "build_catalog_service",
        lambda: CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root),
    )

    result = CliRunner().invoke(cli, ["--json", "catalogs", "list"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["models"] == 1
    entry = payload["entries"][0]
    assert entry["model_id"] == "xiaomi-m365"
    assert entry["kind"] == "drv"
    assert entry["version"] == "1.4.2"
    assert entry["has_sha256"] is False
