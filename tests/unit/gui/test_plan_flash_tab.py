from __future__ import annotations

from pathlib import Path

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.domain.enums import RegionKind
from scooterflasher.domain.models import MemoryRegion
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.plan_flash_tab import PlanFlashTab, _default_backend_factory
from scooterflasher.registry.loader import DeviceRegistry
from scooterflasher.userdata import esc

STM32F1_UID_ADDRESS = 0x1FFFF7E8
STM32F1_UID_LENGTH = 12


def _select_device(state: AppState, model_id: str) -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get(model_id)
    state.set_profile(profile)
    if state.target is None:
        state.set_target(profile.targets[0])


def _select_local_firmware(tab: PlanFlashTab, region_name: str, path: Path, data: bytes) -> None:
    path.write_bytes(data)
    row = tab.selector._rows[region_name]
    row.source_combo.setCurrentIndex(row.source_combo.findData("local"))
    row.path_edit.setText(str(path))


def test_build_plan_button_disabled_until_device_and_target_selected(qtbot) -> None:
    state = AppState()
    tab = PlanFlashTab(state)
    qtbot.addWidget(tab)

    assert tab.build_plan_button.isEnabled() is False

    _select_device(state, "ninebot-g2")
    assert tab.build_plan_button.isEnabled() is True


def test_build_plan_with_nothing_specified_logs_error(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    tab = PlanFlashTab(state)
    qtbot.addWidget(tab)

    tab.build_plan_button.click()

    assert "select firmware, enable mass erase" in tab.plan_view.toPlainText()
    assert tab.flash_button.isEnabled() is False


def test_build_plan_with_invalid_mileage_logs_error(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    tab = PlanFlashTab(state)
    qtbot.addWidget(tab)

    tab.mileage_edit.setText("not-a-number")
    tab.build_plan_button.click()

    assert "mileage must be a number" in tab.plan_view.toPlainText()


def test_extract_uid_checkbox_enabled_only_for_stm32f1_target(qtbot) -> None:
    state = AppState()
    tab = PlanFlashTab(state)
    qtbot.addWidget(tab)

    assert tab.extract_uid_check.isEnabled() is False

    _select_device(state, "ninebot-g2")  # STM32F1 ESC, single target -> auto-selected
    assert tab.extract_uid_check.isEnabled() is True

    registry = DeviceRegistry.load_builtin()
    ble_target = next(t for t in registry.get("xiaomi-pro-2").targets if t.id.endswith("-ble"))
    tab.extract_uid_check.setChecked(True)
    state.set_target(ble_target)
    assert tab.extract_uid_check.isEnabled() is False
    assert tab.extract_uid_check.isChecked() is False  # unchecked when it becomes unsupported


def test_extract_uid_alone_is_enough_to_build_a_plan(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    tab = PlanFlashTab(state)
    qtbot.addWidget(tab)

    tab.extract_uid_check.setChecked(True)
    tab.build_plan_button.click()
    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    assert "select firmware, enable mass erase" not in tab.plan_view.toPlainText()
    assert "uid_extraction" in tab._confirmation_checks


def test_extract_uid_flash_embeds_factory_uid(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    target = state.target
    profile = state.profile
    rule = profile.serial_number_rule
    assert rule is not None and target is not None

    fake = FakeBackend()
    uid_region = MemoryRegion(
        name="factory-uid",
        kind=RegionKind.OTHER,
        start=STM32F1_UID_ADDRESS,
        length=STM32F1_UID_LENGTH,
        writable=False,
    )
    fake.write_memory(target, uid_region, b"\x77" * STM32F1_UID_LENGTH)

    tab = PlanFlashTab(state, backend_factory=lambda _s: fake, backup_root=tmp_path / "backups")
    qtbot.addWidget(tab)

    tab.extract_uid_check.setChecked(True)
    tab.build_plan_button.click()
    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    for checkbox in tab._confirmation_checks.values():
        checkbox.setChecked(True)

    tab.flash_button.click()
    qtbot.waitUntil(lambda: tab.flash_button.isEnabled(), timeout=2000)

    assert "succeeded" in tab.log.toPlainText()
    # The tab disconnects the backend once the flash finishes; reconnect
    # to inspect final state, matching the fake's own contract.
    fake.connected = True
    userdata_blob = fake.read_memory(target, target.region(rule.region))
    parsed = esc.parse(userdata_blob, sn_offset=rule.offset, sn_length=rule.length)
    assert parsed.uid == b"\x77" * STM32F1_UID_LENGTH


def test_build_plan_success_shows_summary_and_confirmations(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    tab = PlanFlashTab(state)
    qtbot.addWidget(tab)

    _select_local_firmware(tab, "firmware", tmp_path / "fw.bin", b"\x01\x02")
    tab.build_plan_button.click()
    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    text = tab.plan_view.toPlainText()
    assert "ninebot-g2" in text
    assert "firmware" in text
    # A local write is always SupportStatus.UNKNOWN, so it always triggers
    # an unverified-artifact confirmation requirement.
    assert len(tab._confirmation_checks) >= 1
    assert tab.flash_button.isEnabled() is True


def test_flash_without_confirmations_checked_is_refused(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    tab = PlanFlashTab(
        state, backend_factory=lambda _s: FakeBackend(), backup_root=tmp_path / "backups"
    )
    qtbot.addWidget(tab)

    _select_local_firmware(tab, "firmware", tmp_path / "fw.bin", b"\x01\x02")
    tab.build_plan_button.click()
    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    tab.flash_button.click()

    assert "check every required confirmation" in tab.log.toPlainText()
    assert "Flashing" not in tab.log.toPlainText()


def test_flash_success_after_confirming(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    fake = FakeBackend()
    tab = PlanFlashTab(state, backend_factory=lambda _s: fake, backup_root=tmp_path / "backups")
    qtbot.addWidget(tab)

    _select_local_firmware(tab, "firmware", tmp_path / "fw.bin", b"\x01\x02")
    tab.build_plan_button.click()
    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    for checkbox in tab._confirmation_checks.values():
        checkbox.setChecked(True)

    tab.flash_button.click()
    qtbot.waitUntil(lambda: tab.flash_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "succeeded" in text
    assert fake.disconnect_calls == 1


def test_default_backend_factory_respects_allow_clone_chip(qapp) -> None:
    state = AppState()
    assert _default_backend_factory(state).allow_clone_chip is False

    state.set_allow_clone_chip(True)
    assert _default_backend_factory(state).allow_clone_chip is True
