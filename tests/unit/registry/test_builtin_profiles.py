"""Golden tests over the real migrated device profiles.

These pin the exact addresses reverse-engineered from the original ScooterFlasher and
its origin/pyqt6@6db108e BLE fix, so a future refactor of the registry or an
accidental profile edit cannot silently drift from the values documented in
docs/migration-from-scooterflasher.md.
"""

from __future__ import annotations

from scooterflasher.domain.enums import Capability, SupportStatus
from scooterflasher.registry.loader import DeviceRegistry

BLE_UNSUPPORTED_MODELS = {
    "ninebot-g2",
    "ninebot-f2",
    "ninebot-f2-plus",
    "ninebot-f2-pro",
    "xiaomi-4-pro",
    "xiaomi-4-pro-plus",
    "xiaomi-4-pro-max",
}


def _registry() -> DeviceRegistry:
    return DeviceRegistry.load_builtin()


def test_builtin_registry_loads_18_models() -> None:
    registry = _registry()
    assert len(registry) == 18


def test_every_builtin_profile_is_experimental_not_falsely_tested() -> None:
    # None of these have hardware-in-the-loop evidence yet; claiming TESTED
    # without it would violate the "no false confidence" requirement.
    for profile in _registry():
        assert profile.support_status == SupportStatus.EXPERIMENTAL


def test_ble_unsupported_models_have_no_ble_target() -> None:
    registry = _registry()
    for model_id in BLE_UNSUPPORTED_MODELS:
        profile = registry.get(model_id)
        target_ids = [t.id for t in profile.targets]
        assert not any("ble" in tid for tid in target_ids), model_id
        assert "UNSUPPORTED" in profile.notes.upper()


def test_ble_supported_models_have_ble_target() -> None:
    registry = _registry()
    for profile in registry:
        if profile.model_id in BLE_UNSUPPORTED_MODELS:
            continue
        target_ids = [t.id for t in profile.targets]
        assert any(tid.endswith("-ble") for tid in target_ids), profile.model_id


def test_xiaomi_m365_default_group_nrf51_addresses_match_pyqt6_fix() -> None:
    # Corrected addresses from origin/pyqt6@6db108e, default (non-V2_BLE_PREFIX) group.
    profile = _registry().get("xiaomi-m365")
    ble = next(t for t in profile.targets if t.id.endswith("-ble"))
    firmware = ble.region("firmware")
    userdata = ble.region("userdata")
    bootloader = ble.region("bootloader")
    uicr = ble.region("uicr")

    assert firmware.start == 0x18000
    assert userdata.start == 0x3B400
    assert bootloader.start == 0x3C000
    assert uicr.start == 0x10001000
    assert uicr.length == 1024


def test_xiaomi_pro2_v2_ble_prefix_group_nrf51_addresses_match_pyqt6_fix() -> None:
    # V2_BLE_PREFIX group (pro2, 1s, lite/essential, mi3): different offsets.
    profile = _registry().get("xiaomi-pro-2")
    ble = next(t for t in profile.targets if t.id.endswith("-ble"))
    firmware = ble.region("firmware")
    userdata = ble.region("userdata")
    bootloader = ble.region("bootloader")

    assert firmware.start == 0x1B000
    assert userdata.start == 0x3B800
    assert bootloader.start == 0x3D000


def test_v2_ble_prefix_group_shares_addresses() -> None:
    registry = _registry()
    for model_id in ("xiaomi-pro-2", "xiaomi-1s", "xiaomi-essential", "xiaomi-mi3"):
        profile = registry.get(model_id)
        ble = next(t for t in profile.targets if t.id.endswith("-ble"))
        assert ble.region("firmware").start == 0x1B000
        assert ble.region("userdata").start == 0x3B800
        assert ble.region("bootloader").start == 0x3D000


def test_esc_userdata_offset_differs_by_brand_group() -> None:
    registry = _registry()
    xiaomi_v1 = registry.get("xiaomi-m365")
    ninebot = registry.get("ninebot-max")
    xiaomi_v2 = registry.get("xiaomi-4-pro-plus")

    esc = next(t for t in xiaomi_v1.targets if t.id.endswith("-esc"))
    assert esc.region("userdata").start == 0x0800F800

    esc = next(t for t in ninebot.targets if t.id.endswith("-esc"))
    assert esc.region("userdata").start == 0x0801C000

    esc = next(t for t in xiaomi_v2.targets if t.id.endswith("-esc"))
    assert esc.region("userdata").start == 0x0801C000


def test_serial_number_rules_match_known_group_patterns() -> None:
    registry = _registry()

    m365_rule = registry.get("xiaomi-m365").serial_number_rule
    assert m365_rule is not None
    assert m365_rule.offset == 32
    assert m365_rule.length == 14
    assert m365_rule.pattern == r"^[0-9]{5}/[0-9]{8}$"

    ninebot_rule = registry.get("ninebot-max").serial_number_rule
    assert ninebot_rule is not None
    assert ninebot_rule.offset == 32
    assert ninebot_rule.pattern == r"^[A-Z0-9]{14}$"

    xiaomi_v2_rule = registry.get("xiaomi-4-pro-plus").serial_number_rule
    assert xiaomi_v2_rule is not None
    assert xiaomi_v2_rule.offset == 168
    assert xiaomi_v2_rule.pattern == r"^[0-9]{5}/[A-Z0-9]{14}$"


def test_no_profile_claims_raspberry_pi_gpio_as_tested() -> None:
    # Better ScooterFlasher hasn't hardware-verified the ported GPIO transport yet.
    for profile in _registry():
        for ac in profile.adapter_constraints:
            if ac.adapter.value == "raspberrypi-gpio":
                assert ac.status != SupportStatus.TESTED


def test_all_models_declare_backup_capability() -> None:
    for profile in _registry():
        assert profile.capability_status(Capability.BACKUP) != SupportStatus.UNKNOWN
