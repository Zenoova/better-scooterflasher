from __future__ import annotations

from pathlib import Path

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.verify_tab import VerifyTab, _default_backend_factory
from scooterflasher.registry.loader import DeviceRegistry


def _select_device(state: AppState, model_id: str) -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get(model_id)
    state.set_profile(profile)
    if state.target is None:
        state.set_target(profile.targets[0])


def _select_local_firmware(tab: VerifyTab, region_name: str, path: Path, data: bytes) -> None:
    path.write_bytes(data)
    row = tab.selector._rows[region_name]
    row.source_combo.setCurrentIndex(row.source_combo.findData("local"))
    row.path_edit.setText(str(path))


def test_verify_button_disabled_until_device_and_target_selected(qtbot) -> None:
    state = AppState()
    tab = VerifyTab(state)
    qtbot.addWidget(tab)

    assert tab.verify_button.isEnabled() is False

    _select_device(state, "ninebot-g2")
    assert tab.verify_button.isEnabled() is True


def test_verify_without_selection_logs_error_and_does_not_disable(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    tab = VerifyTab(state, backend_factory=lambda _s: FakeBackend())
    qtbot.addWidget(tab)

    tab.verify_button.click()

    assert "select at least one region" in tab.log.toPlainText()
    assert tab.verify_button.isEnabled() is True


def test_verify_success_reports_ok(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    fake = FakeBackend()
    tab = VerifyTab(state, backend_factory=lambda _s: fake)
    qtbot.addWidget(tab)

    # FakeBackend's memory buffer defaults to 0xFF (erased) until written,
    # so matching that value verifies true without a prior write step.
    _select_local_firmware(tab, "firmware", tmp_path / "fw.bin", b"\xff\xff")

    tab.verify_button.click()
    qtbot.waitUntil(lambda: tab.verify_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "OK" in text
    assert "firmware" in text


def test_verify_mismatch_reports_fail(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    fake = FakeBackend(verify_mismatch_regions={"firmware"})
    tab = VerifyTab(state, backend_factory=lambda _s: fake)
    qtbot.addWidget(tab)

    _select_local_firmware(tab, "firmware", tmp_path / "fw.bin", b"\xff\xff")

    tab.verify_button.click()
    qtbot.waitUntil(lambda: tab.verify_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "FAIL" in text
    assert "firmware" in text


def test_default_backend_factory_respects_allow_clone_chip(qapp) -> None:
    state = AppState()
    assert _default_backend_factory(state).allow_clone_chip is False

    state.set_allow_clone_chip(True)
    assert _default_backend_factory(state).allow_clone_chip is True
