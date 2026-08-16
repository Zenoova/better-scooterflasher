from __future__ import annotations

from scooterflasher.gui.main_window import MainWindow
from scooterflasher.gui.state import AppState
from scooterflasher.registry.loader import DeviceRegistry


def test_defaults_to_a_fresh_app_state_when_none_given(qtbot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    assert isinstance(window.state, AppState)


def test_uses_the_given_app_state(qtbot) -> None:
    state = AppState()
    window = MainWindow(state)
    qtbot.addWidget(window)
    assert window.state is state


def test_every_tab_is_registered(qtbot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)

    titles = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    assert titles == ["Doctor", "Probe", "Catalog", "Backup", "Plan && Flash", "Verify", "Restore"]


def test_sidebar_selection_is_visible_to_every_tab(qtbot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)

    registry = DeviceRegistry.load_builtin()
    profile = registry.get("ninebot-g2")
    # Drives the same AppState.set_profile() the DevicePanel's own
    # selection handling calls - DevicePanel's search/list wiring is
    # already covered in test_device_panel.py, so this only needs to
    # confirm the *sharing*, not re-exercise the picker itself.
    window.state.set_profile(profile)

    assert window.state.profile is not None
    assert window.state.profile.model_id == "ninebot-g2"
    # Every tab shares the same AppState instance, so it already sees the
    # selection - there is no per-tab copy to check separately.
    assert window.probe_tab.state is window.state
    assert window.backup_tab.state is window.state
    assert window.plan_flash_tab.state is window.state
    assert window.verify_tab.state is window.state
    assert window.restore_tab.state is window.state
    assert window.catalog_tab.state is window.state
