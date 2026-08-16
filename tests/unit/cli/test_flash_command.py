"""``scooterflasher flash`` needs a backend; these tests monkeypatch
build_backend with a FakeBackend so the whole command - including the
userdata patch stage - runs without real hardware."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner, Result

import scooterflasher.cli.commands.flash as flash_module
from scooterflasher.backend.fake import FakeBackend
from scooterflasher.cli.main import cli
from scooterflasher.domain.enums import RegionKind
from scooterflasher.domain.models import MemoryRegion
from scooterflasher.registry.loader import DeviceRegistry
from scooterflasher.userdata import esc

STM32F1_UID_ADDRESS = 0x1FFFF7E8
STM32F1_UID_LENGTH = 12


def _run(args: list[str], tmp_path: Path, monkeypatch, backend: FakeBackend) -> Result:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    monkeypatch.setattr(flash_module, "build_backend", lambda *a, **k: backend)
    return CliRunner().invoke(cli, args)


def test_extract_uid_flag_embeds_factory_uid_in_userdata(tmp_path: Path, monkeypatch) -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("ninebot-g2")
    target = profile.targets[0]
    rule = profile.serial_number_rule
    assert rule is not None

    backend = FakeBackend(chip_id="fake-chip")
    uid_region = MemoryRegion(
        name="factory-uid",
        kind=RegionKind.OTHER,
        start=STM32F1_UID_ADDRESS,
        length=STM32F1_UID_LENGTH,
        writable=False,
    )
    backend.write_memory(target, uid_region, b"\x99" * STM32F1_UID_LENGTH)

    fw_path = tmp_path / "fw.bin"
    fw_path.write_bytes(b"\x01" * 100)

    result = _run(
        [
            "flash",
            "--device",
            "ninebot-g2",
            "--adapter",
            "stlink",
            "--write",
            f"firmware={fw_path}",
            "--extract-uid",
            "--confirm",
            "uid_extraction",
            "--confirm",
            f"unverified_artifact:local:{fw_path}",
            "--confirm",
            "experimental_profile:experimental",
        ],
        tmp_path,
        monkeypatch,
        backend,
    )

    assert result.exit_code == 0, result.output
    assert "succeeded" in result.output

    # The command disconnects the backend in its own finally block;
    # reconnect to inspect final state, matching the fake's own contract.
    backend.connected = True
    userdata_blob = backend.read_memory(target, target.region(rule.region))
    parsed = esc.parse(userdata_blob, sn_offset=rule.offset, sn_length=rule.length)
    assert parsed.uid == b"\x99" * STM32F1_UID_LENGTH
