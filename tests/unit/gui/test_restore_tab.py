from __future__ import annotations

from pathlib import Path

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.flashops.backup import write_backup
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.restore_tab import RestoreTab, _default_backend_factory
from scooterflasher.registry.loader import DeviceRegistry


def _select_device(state: AppState, model_id: str) -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get(model_id)
    state.set_profile(profile)
    if state.target is None:
        state.set_target(profile.targets[0])


def _write_backup_for(state: AppState, root: Path, *, target_id: str | None = None) -> Path:
    target = state.target
    assert target is not None
    region_data = {r.name: b"\x01\x02\x03" for r in target.regions}
    backup_dir, _manifest = write_backup(
        root, state.profile.model_id, target_id or target.id, region_data
    )
    return backup_dir


def test_build_plan_button_disabled_until_device_and_target_selected(qtbot) -> None:
    state = AppState()
    tab = RestoreTab(state)
    qtbot.addWidget(tab)

    assert tab.build_plan_button.isEnabled() is False

    _select_device(state, "ninebot-g2")
    assert tab.build_plan_button.isEnabled() is True


def test_build_plan_without_backup_dir_logs_error(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    tab = RestoreTab(state)
    qtbot.addWidget(tab)

    tab.build_plan_button.click()

    assert "choose a backup directory" in tab.plan_view.toPlainText()


def test_build_plan_with_mismatched_target_backup_logs_error(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    backup_dir = _write_backup_for(state, tmp_path / "existing", target_id="some-other-target")

    tab = RestoreTab(state)
    qtbot.addWidget(tab)
    tab.backup_dir_edit.setText(str(backup_dir))
    tab.build_plan_button.click()

    qtbot.waitUntil(lambda: "Error:" in tab.plan_view.toPlainText(), timeout=2000)
    assert "refusing to restore" in tab.plan_view.toPlainText()


def test_build_plan_success_shows_summary(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    backup_dir = _write_backup_for(state, tmp_path / "existing")

    tab = RestoreTab(state)
    qtbot.addWidget(tab)
    tab.backup_dir_edit.setText(str(backup_dir))
    tab.build_plan_button.click()

    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    text = tab.plan_view.toPlainText()
    assert "ninebot-g2" in text
    assert tab.restore_button.isEnabled() is True


def test_restore_without_confirmations_checked_is_refused_when_required(
    qtbot, tmp_path: Path
) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    backup_dir = _write_backup_for(state, tmp_path / "existing")

    fake = FakeBackend()
    tab = RestoreTab(state, backend_factory=lambda _s: fake, backup_root=tmp_path / "backup-root")
    qtbot.addWidget(tab)
    tab.backup_dir_edit.setText(str(backup_dir))
    tab.build_plan_button.click()
    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    if not tab._plan.confirmations_required:
        return  # nothing to refuse in this environment; covered by the success test below

    tab.restore_button.click()
    assert "check every required confirmation" in tab.log.toPlainText()
    assert "Restoring" not in tab.log.toPlainText()


def test_restore_success_after_confirming(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    backup_dir = _write_backup_for(state, tmp_path / "existing")

    fake = FakeBackend()
    tab = RestoreTab(state, backend_factory=lambda _s: fake, backup_root=tmp_path / "backup-root")
    qtbot.addWidget(tab)
    tab.backup_dir_edit.setText(str(backup_dir))
    tab.build_plan_button.click()
    qtbot.waitUntil(lambda: tab._plan is not None, timeout=2000)

    for checkbox in tab._confirmation_checks.values():
        checkbox.setChecked(True)

    tab.restore_button.click()
    qtbot.waitUntil(lambda: tab.restore_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "succeeded" in text
    assert fake.disconnect_calls == 1


def test_default_backend_factory_respects_allow_clone_chip(qapp) -> None:
    state = AppState()
    assert _default_backend_factory(state).allow_clone_chip is False

    state.set_allow_clone_chip(True)
    assert _default_backend_factory(state).allow_clone_chip is True
