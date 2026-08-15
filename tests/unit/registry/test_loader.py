"""Unit tests for the registry loader's own mechanics (parsing, duplicate
detection, alias collisions) using small hand-written fixture files, kept
separate from the golden tests over the real built-in profiles."""

from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.registry.loader import (
    AliasCollisionError,
    DeviceRegistry,
    DuplicateModelIdError,
    ProfileParseError,
    UnknownModelError,
    parse_profile_file,
)

_MINIMAL_PROFILE = """
schema_version: 1
model_id: {model_id}
display_name: Test Model
manufacturer: Test
aliases: {aliases}
targets:
  - id: {model_id}-esc
    mcu:
      name: Test MCU
      family: TestFamily
      core: Cortex-M3
      flash_size_bytes: 65536
      ram_size_bytes: 8192
      page_size_bytes: 1024
    regions:
      - name: firmware
        kind: firmware
        start: 0
        length: 4096
support_status: experimental
"""


def _write(path: Path, model_id: str, aliases: list[str] | None = None) -> Path:
    file_path = path / f"{model_id}.yaml"
    file_path.write_text(_MINIMAL_PROFILE.format(model_id=model_id, aliases=aliases or []))
    return file_path


def test_parse_single_profile_file(tmp_path: Path) -> None:
    path = _write(tmp_path, "test-scooter")
    profile = parse_profile_file(path)
    assert profile.model_id == "test-scooter"


def test_parse_invalid_yaml_raises_profile_parse_error(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("not: valid: yaml: [")
    with pytest.raises(ProfileParseError):
        parse_profile_file(path)


def test_parse_schema_violation_raises_profile_parse_error(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("model_id: bad\ndisplay_name: x\n")  # missing required fields
    with pytest.raises(ProfileParseError):
        parse_profile_file(path)


def test_from_directory_loads_all_profiles(tmp_path: Path) -> None:
    _write(tmp_path, "model-a")
    _write(tmp_path, "model-b")
    registry = DeviceRegistry.from_directory(tmp_path)
    assert len(registry) == 2
    assert "model-a" in registry
    assert "model-b" in registry


def test_duplicate_model_id_across_files_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "one.yaml").write_text(_MINIMAL_PROFILE.format(model_id="dup", aliases=[]))
    (tmp_path / "two.yaml").write_text(_MINIMAL_PROFILE.format(model_id="dup", aliases=[]))
    with pytest.raises(DuplicateModelIdError):
        DeviceRegistry.from_directory(tmp_path)


def test_alias_colliding_with_another_model_id_is_rejected(tmp_path: Path) -> None:
    _write(tmp_path, "model-a")
    _write(tmp_path, "model-b", aliases=["model-a"])
    with pytest.raises(AliasCollisionError):
        DeviceRegistry.from_directory(tmp_path)


def test_get_by_alias(tmp_path: Path) -> None:
    _write(tmp_path, "model-a", aliases=["old-name"])
    registry = DeviceRegistry.from_directory(tmp_path)
    assert registry.get("old-name").model_id == "model-a"
    assert registry.get("model-a") is registry.get("old-name")


def test_get_unknown_model_raises() -> None:
    registry = DeviceRegistry.from_profiles([])
    with pytest.raises(UnknownModelError):
        registry.get("nonexistent")
