"""``scooterflasher probe`` needs a backend; these tests monkeypatch
build_backend with a FakeBackend (optionally pre-seeded with a known
userdata blob) so the whole command runs without real hardware."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner, Result

import scooterflasher.cli.commands.probe as probe_module
from scooterflasher.backend.fake import FakeBackend
from scooterflasher.cli.main import cli
from scooterflasher.registry.loader import DeviceRegistry
from scooterflasher.userdata import esc


def _run(args: list[str], tmp_path: Path, monkeypatch, backend: FakeBackend) -> Result:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    monkeypatch.setattr(probe_module, "build_backend", lambda *a, **k: backend)
    return CliRunner().invoke(cli, args)


def _seeded_backend_for(model_id: str, target_id: str, **fields: object) -> FakeBackend:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get(model_id)
    target = next(t for t in profile.targets if t.id == target_id)
    rule = profile.serial_number_rule
    assert rule is not None and rule.target_id == target_id

    blob = esc.serialize(esc.create_blank(), sn_offset=rule.offset, sn_length=rule.length, **fields)
    backend = FakeBackend(chip_id="fake-chip")
    backend.write_memory(target, target.region(rule.region), blob)
    return backend


def test_probe_json_includes_userdata_when_available(tmp_path: Path, monkeypatch) -> None:
    backend = _seeded_backend_for(
        "ninebot-g2", "ninebot-g2-esc", serial="N4GSD0000C0001", mileage_km=12.5, activated=True
    )
    result = _run(
        ["--json", "probe", "--device", "ninebot-g2", "--adapter", "stlink"],
        tmp_path,
        monkeypatch,
        backend,
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["userdata"]["serial"] == "N4GSD0000C0001"
    assert payload["userdata"]["mileage_km"] == 12.5
    assert payload["userdata"]["activated"] is True


def test_probe_text_output_includes_userdata(tmp_path: Path, monkeypatch) -> None:
    backend = _seeded_backend_for(
        "ninebot-g2", "ninebot-g2-esc", serial="N4GSD0000C0001", mileage_km=3.2, activated=False
    )
    result = _run(
        ["probe", "--device", "ninebot-g2", "--adapter", "stlink"], tmp_path, monkeypatch, backend
    )
    assert result.exit_code == 0, result.output
    assert "serial number:    N4GSD0000C0001" in result.output
    assert "total mileage:    3.2 km" in result.output
    assert "activated:        False" in result.output


def test_probe_userdata_is_null_when_blob_has_no_magic(tmp_path: Path, monkeypatch) -> None:
    # A fresh/never-written FakeBackend has a 0xFF-filled buffer, so the
    # ESC codec's magic-bytes check fails - simulates a blank/erased target.
    backend = FakeBackend(chip_id="fake-chip")
    result = _run(
        ["--json", "probe", "--device", "ninebot-g2", "--adapter", "stlink"],
        tmp_path,
        monkeypatch,
        backend,
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["userdata"] is None


def test_probe_text_output_notes_unavailable_userdata(tmp_path: Path, monkeypatch) -> None:
    backend = FakeBackend(chip_id="fake-chip")
    result = _run(
        ["probe", "--device", "ninebot-g2", "--adapter", "stlink"], tmp_path, monkeypatch, backend
    )
    assert result.exit_code == 0, result.output
    assert "userdata:         unavailable" in result.output


def test_clone_chip_flag_is_threaded_to_build_backend(tmp_path: Path, monkeypatch) -> None:
    calls: list[dict[str, object]] = []
    backend = FakeBackend(chip_id="fake-chip")

    def fake_build_backend(*_args: object, **kwargs: object) -> FakeBackend:
        calls.append(kwargs)
        return backend

    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    monkeypatch.setattr(probe_module, "build_backend", fake_build_backend)
    result = CliRunner().invoke(
        cli, ["probe", "--device", "ninebot-g2", "--adapter", "stlink", "--clone-chip"]
    )

    assert result.exit_code == 0, result.output
    assert calls[0]["allow_clone_chip"] is True


def test_clone_chip_flag_defaults_off(tmp_path: Path, monkeypatch) -> None:
    calls: list[dict[str, object]] = []
    backend = FakeBackend(chip_id="fake-chip")

    def fake_build_backend(*_args: object, **kwargs: object) -> FakeBackend:
        calls.append(kwargs)
        return backend

    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    monkeypatch.setattr(probe_module, "build_backend", fake_build_backend)
    result = CliRunner().invoke(cli, ["probe", "--device", "ninebot-g2", "--adapter", "stlink"])

    assert result.exit_code == 0, result.output
    assert calls[0]["allow_clone_chip"] is False
