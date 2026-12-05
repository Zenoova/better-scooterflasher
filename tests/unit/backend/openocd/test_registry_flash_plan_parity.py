"""End-to-end proof that the registry's hardware addresses reach the
actual OpenOCD command line - not just that the YAML parses, and not
just that the backend passes through *some* address generically (already
covered by test_backend.py's synthetic-target tests).

One representative profile per hardware-layout family (see
test_hardware_parity.py) is loaded from the real, built-in registry and
driven through OpenOCDBackend.erase()/write_memory() with a fake
subprocess; the resulting argv is asserted to contain the exact addresses
origin/pyqt6@6db108e (BLE) / core.py (ESC) use - see
docs/migration-from-scooterflasher.md for the full provenance.
"""

from __future__ import annotations

from scooterflasher.backend.openocd.adapters import AdapterConfig
from scooterflasher.backend.openocd.backend import OpenOCDBackend
from scooterflasher.domain.enums import AdapterKind
from scooterflasher.domain.models import Target
from scooterflasher.registry.loader import DeviceRegistry


class _FakeProcess:
    def __init__(self) -> None:
        self.returncode = 0

    def communicate(self, timeout: float | None = None) -> tuple[bytes, None]:
        return b"", None

    def kill(self) -> None:
        pass


def _capturing_backend() -> tuple[OpenOCDBackend, list[str]]:
    captured: list[str] = []

    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        captured.append(" ".join(argv))
        return _FakeProcess()

    backend = OpenOCDBackend(
        adapter_config=AdapterConfig(kind=AdapterKind.RASPBERRY_PI_GPIO),
        popen_factory=factory,
    )
    return backend, captured


def _ble_target(model_id: str) -> Target:
    profile = DeviceRegistry.load_builtin().get(model_id)
    return next(t for t in profile.targets if t.id.endswith("-ble"))


def _esc_target(model_id: str) -> Target:
    profile = DeviceRegistry.load_builtin().get(model_id)
    return next(t for t in profile.targets if t.id.endswith("-esc"))


def test_ble_legacy_profile_erase_commands_use_real_addresses() -> None:
    target = _ble_target("xiaomi-m365")
    backend, captured = _capturing_backend()
    backend.erase(target, None)
    joined = " ".join(captured)
    assert "flash erase_address 0x18000" in joined  # firmware
    assert "flash erase_address 0x3b400" in joined  # userdata
    assert "flash erase_address 0x3c000" in joined  # bootloader
    assert "flash erase_address 0x10001000" in joined  # uicr


def test_ble_prefix_profile_erase_commands_use_real_addresses() -> None:
    target = _ble_target("xiaomi-pro-2")
    backend, captured = _capturing_backend()
    backend.erase(target, None)
    joined = " ".join(captured)
    assert "flash erase_address 0x1b000" in joined  # firmware
    assert "flash erase_address 0x3b800" in joined  # userdata
    assert "flash erase_address 0x3d000" in joined  # bootloader
    assert "flash erase_address 0x10001000" in joined  # uicr


def test_ble_legacy_bootloader_write_targets_0x3c000() -> None:
    target = _ble_target("ninebot-max")
    backend, captured = _capturing_backend()
    backend.write_memory(target, target.region("bootloader"), b"\x01\x02")
    assert "program" in captured[0]
    assert "0x3c000" in captured[0]


def test_esc_xiaomi_v1_userdata_write_targets_0x800f800() -> None:
    target = _esc_target("xiaomi-m365")
    backend, captured = _capturing_backend()
    backend.write_memory(target, target.region("userdata"), b"\x01\x02")
    assert "program" in captured[0]
    assert "0x800f800" in captured[0]


def test_esc_ninebot_userdata_write_targets_0x801c000() -> None:
    target = _esc_target("ninebot-max")
    backend, captured = _capturing_backend()
    backend.write_memory(target, target.region("userdata"), b"\x01\x02")
    assert "program" in captured[0]
    assert "0x801c000" in captured[0]


def test_esc_erase_commands_stay_inside_the_stm32_flash_bank() -> None:
    # STM32F1 flash is mapped at 0x08000000. OpenOCD has no flash bank at
    # address 0, so bank-relative offsets cannot be erased or programmed.
    target = _esc_target("xiaomi-m365")
    backend, captured = _capturing_backend()
    backend.erase(target, None)
    joined = " ".join(captured)
    assert "flash erase_address 0x8000000 " in joined  # bootloader
    assert "flash erase_address 0x8001000 " in joined  # firmware
    assert "flash erase_address 0x800f800 " in joined  # userdata
