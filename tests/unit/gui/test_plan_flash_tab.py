from __future__ import annotations

from pathlib import Path

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.plan_flash_tab import PlanFlashTab, _default_backend_factory
from scooterflasher.registry.loader import DeviceRegistry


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
