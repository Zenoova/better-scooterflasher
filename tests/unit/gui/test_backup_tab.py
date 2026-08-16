from __future__ import annotations

from pathlib import Path

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.flashops.backup import read_backup
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.backup_tab import BackupTab, _default_backend_factory
from scooterflasher.registry.loader import DeviceRegistry


def _select_device(state: AppState, model_id: str) -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get(model_id)
    state.set_profile(profile)
    if state.target is None:
        state.set_target(profile.targets[0])


def test_backup_button_disabled_until_device_and_target_selected(qtbot) -> None:
    state = AppState()
    tab = BackupTab(state)
    qtbot.addWidget(tab)

    assert tab.backup_button.isEnabled() is False

    _select_device(state, "ninebot-g2")
    assert tab.backup_button.isEnabled() is True


def test_backup_success_writes_and_validates_backup(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")

    backup_root = tmp_path / "backups"
    fake = FakeBackend(chip_id="fake-chip")
    tab = BackupTab(state, backend_factory=lambda _state: fake, backup_root=backup_root)
    qtbot.addWidget(tab)

    tab.backup_button.click()
    qtbot.waitUntil(lambda: tab.backup_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "Backup written to" in text
    assert fake.disconnect_calls == 1

    backup_dirs = list(backup_root.iterdir())
    assert len(backup_dirs) == 1
    manifest, region_data = read_backup(backup_dirs[0])
    assert manifest.model_id == "ninebot-g2"
    assert manifest.target_id == state.target.id
    assert set(region_data) == {r.name for r in state.target.regions}


def test_backup_refuses_on_chip_mismatch(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    target_id = state.target.id

    backup_root = tmp_path / "backups"
    fake = FakeBackend(mismatched_targets={target_id})
    tab = BackupTab(state, backend_factory=lambda _state: fake, backup_root=backup_root)
    qtbot.addWidget(tab)

    tab.backup_button.click()
    qtbot.waitUntil(lambda: tab.backup_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "Error:" in text
    assert "does not match target" in text
    assert not backup_root.exists()


def test_backend_is_disconnected_even_on_failure(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")

    fake = FakeBackend(mismatched_targets={state.target.id})
    tab = BackupTab(state, backend_factory=lambda _state: fake, backup_root=tmp_path / "backups")
    qtbot.addWidget(tab)

    tab.backup_button.click()
    qtbot.waitUntil(lambda: tab.backup_button.isEnabled(), timeout=2000)

    assert fake.disconnect_calls == 1


def test_default_backend_factory_respects_allow_clone_chip(qapp) -> None:
    state = AppState()
    assert _default_backend_factory(state).allow_clone_chip is False

    state.set_allow_clone_chip(True)
    assert _default_backend_factory(state).allow_clone_chip is True
