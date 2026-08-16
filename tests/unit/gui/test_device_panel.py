from __future__ import annotations

from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.device_panel import DevicePanel


def test_lists_every_registered_profile(qtbot) -> None:
    state = AppState()
    panel = DevicePanel(state)
    qtbot.addWidget(panel)
    assert panel.device_list.count() == len(state.registry)


def test_search_filters_the_list(qtbot) -> None:
    state = AppState()
    panel = DevicePanel(state)
    qtbot.addWidget(panel)

    qtbot.keyClicks(panel.search, "g2")
    assert panel.device_list.count() == 1
    assert "ninebot-g2" in panel.device_list.item(0).text()


def test_clearing_search_restores_full_list(qtbot) -> None:
    state = AppState()
    panel = DevicePanel(state)
    qtbot.addWidget(panel)

    qtbot.keyClicks(panel.search, "g2")
    panel.search.clear()
    assert panel.device_list.count() == len(state.registry)


def test_selecting_single_target_device_auto_selects_target(qtbot) -> None:
    state = AppState()
    panel = DevicePanel(state)
    qtbot.addWidget(panel)

    qtbot.keyClicks(panel.search, "ninebot-g2")
    panel.device_list.setCurrentRow(0)

    assert state.profile is not None
    assert state.profile.model_id == "ninebot-g2"
    assert state.target is not None
    assert state.target.id == "ninebot-g2-esc"
    assert panel.target_combo.count() == 1


def test_selecting_multi_target_device_populates_combo_without_auto_select(qtbot) -> None:
    state = AppState()
    panel = DevicePanel(state)
    qtbot.addWidget(panel)

    qtbot.keyClicks(panel.search, "xiaomi-pro-2")
    panel.device_list.setCurrentRow(0)

    assert state.profile is not None
    assert state.profile.model_id == "xiaomi-pro-2"
    assert state.target is None
    assert panel.target_combo.count() == 2


def test_choosing_a_target_from_the_combo_updates_state(qtbot) -> None:
    state = AppState()
    panel = DevicePanel(state)
    qtbot.addWidget(panel)

    qtbot.keyClicks(panel.search, "xiaomi-pro-2")
    panel.device_list.setCurrentRow(0)
    ble_index = next(
        i
        for i in range(panel.target_combo.count())
        if panel.target_combo.itemData(i).endswith("-ble")
    )
    panel.target_combo.setCurrentIndex(ble_index)

    assert state.target is not None
    assert state.target.id == "xiaomi-pro-2-ble"
