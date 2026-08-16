from __future__ import annotations

from pathlib import Path

from scooterflasher.domain.enums import AdapterKind
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.adapter_panel import AdapterPanel


def _select_kind(panel: AdapterPanel, kind: AdapterKind) -> None:
    index = panel.kind_combo.findData(kind)
    panel.kind_combo.setCurrentIndex(index)


def test_defaults_to_first_non_auto_kind_and_publishes_initial_config(qtbot) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    kinds = [panel.kind_combo.itemData(i) for i in range(panel.kind_combo.count())]
    assert AdapterKind.AUTO not in kinds
    assert state.adapter_config.kind == panel.kind_combo.currentData()


def test_stock_adapter_serial_field_updates_state(qtbot) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    _select_kind(panel, AdapterKind.STLINK)
    panel.serial_edit.setText("ABC123")

    assert state.adapter_config.kind == AdapterKind.STLINK
    assert state.adapter_config.serial == "ABC123"


def test_blank_serial_is_none(qtbot) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    _select_kind(panel, AdapterKind.STLINK)
    panel.serial_edit.setText("  ")

    assert state.adapter_config.serial is None


def test_gpio_kind_switches_page_and_updates_state(qtbot) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    _select_kind(panel, AdapterKind.RASPBERRY_PI_GPIO)
    assert panel.pages.currentWidget() is panel._gpio_page

    panel.gpio_swdio.setValue(5)
    panel.gpio_swclk.setValue(6)

    assert state.adapter_config.kind == AdapterKind.RASPBERRY_PI_GPIO
    assert state.adapter_config.gpio_swdio == 5
    assert state.adapter_config.gpio_swclk == 6
    assert state.adapter_config.gpio_reset is None


def test_gpio_srst_toggle_enables_reset_pin(qtbot) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    _select_kind(panel, AdapterKind.RASPBERRY_PI_GPIO)
    assert panel.gpio_reset.isEnabled() is False

    panel.srst_wired.setChecked(True)
    assert panel.gpio_reset.isEnabled() is True
    panel.gpio_reset.setValue(17)

    assert state.adapter_config.gpio_reset == 17

    panel.srst_wired.setChecked(False)
    assert panel.gpio_reset.isEnabled() is False
    assert state.adapter_config.gpio_reset is None


def test_custom_kind_requires_path_before_publishing(qtbot, tmp_path: Path) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    _select_kind(panel, AdapterKind.STLINK)
    baseline = state.adapter_config

    _select_kind(panel, AdapterKind.CUSTOM)
    assert panel.pages.currentWidget() is panel._custom_page
    assert panel.error_label.text() != ""
    assert state.adapter_config is baseline

    cfg_path = tmp_path / "interface.cfg"
    panel.custom_path_edit.setText(str(cfg_path))

    assert panel.error_label.text() == ""
    assert state.adapter_config.kind == AdapterKind.CUSTOM
    assert state.adapter_config.custom_interface_cfg == cfg_path


def test_blank_clock_field_uses_settings_default(qtbot) -> None:
    state = AppState()
    state.settings.default_clock_khz = 4000
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    _select_kind(panel, AdapterKind.STLINK)
    panel.clock_edit.clear()

    assert state.adapter_config.clock_khz == 4000


def test_explicit_clock_value_overrides_default(qtbot) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    _select_kind(panel, AdapterKind.STLINK)
    panel.clock_edit.setText("1500")

    assert state.adapter_config.clock_khz == 1500


def test_clone_chip_checkbox_defaults_off_and_updates_state(qtbot) -> None:
    state = AppState()
    panel = AdapterPanel(state)
    qtbot.addWidget(panel)

    assert panel.clone_chip_check.isChecked() is False
    assert state.allow_clone_chip is False

    panel.clone_chip_check.setChecked(True)
    assert state.allow_clone_chip is True

    panel.clone_chip_check.setChecked(False)
    assert state.allow_clone_chip is False
