from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.config.settings import Settings, SettingsError, load_settings, save_settings
from scooterflasher.domain.enums import AdapterKind


def test_load_settings_returns_defaults_when_no_file_exists(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    settings = load_settings()
    assert settings.default_adapter == AdapterKind.AUTO
    assert len(settings.catalog_sources) == 1
    assert settings.catalog_sources[0].name == "builtin"


def test_save_then_load_round_trips(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    settings = Settings(default_adapter=AdapterKind.RASPBERRY_PI_GPIO, default_gpio_chip=1)
    save_settings(settings)

    loaded = load_settings()
    assert loaded.default_adapter == AdapterKind.RASPBERRY_PI_GPIO
    assert loaded.default_gpio_chip == 1


def test_save_writes_atomically_no_leftover_temp_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    save_settings(Settings())
    config_dir = tmp_path / "config"
    assert all(not p.name.startswith(".tmp-") for p in config_dir.iterdir())


def test_invalid_json_raises_settings_error(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "settings.json").write_text("{not valid json")
    with pytest.raises(SettingsError):
        load_settings()


def test_schema_violation_raises_settings_error(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "settings.json").write_text('{"default_adapter": "not-a-real-adapter"}')
    with pytest.raises(SettingsError):
        load_settings()
