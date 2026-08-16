"""Programming-adapter configuration: the GUI equivalent of the CLI
wizard's ``pick_adapter_config`` prompt sequence, kept field-for-field
identical (same defaults, same "blank clock = settings default" rule,
same per-kind fields) so switching between CLI and GUI doesn't retrain
the user on a different set of options.

Every field change rebuilds an AdapterConfig and pushes it into AppState
immediately - there is no separate "Apply" step, matching how the rest
of the sidebar (DevicePanel) behaves. AdapterConfig.__post_init__ can
reject an in-progress edit (most commonly: kind=custom before a path has
been typed); when that happens we show the error inline and leave
AppState holding the last valid config rather than propagating a broken
one.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from scooterflasher.backend.openocd.adapters import AdapterConfig
from scooterflasher.config.settings import Settings
from scooterflasher.domain.enums import AdapterKind
from scooterflasher.gui.state import AppState

_KINDS = [k for k in AdapterKind if k != AdapterKind.AUTO]
_GPIO_PIN_MAX = 63


class AdapterPanel(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        settings = state.settings

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Adapter"))

        self.kind_combo = QComboBox()
        for kind in _KINDS:
            self.kind_combo.addItem(kind.value, kind)
        self.kind_combo.currentIndexChanged.connect(self._on_kind_changed)
        layout.addWidget(self.kind_combo)

        self.pages = QStackedWidget()
        layout.addWidget(self.pages)

        self._stock_page, self.serial_edit = self._build_stock_page()
        self.pages.addWidget(self._stock_page)

        self._gpio_page, gpio_fields = self._build_gpio_page(settings)
        self.gpio_chip, self.gpio_swdio, self.gpio_swclk, self.srst_wired, self.gpio_reset = (
            gpio_fields
        )
        self.pages.addWidget(self._gpio_page)

        self._custom_page, self.custom_path_edit = self._build_custom_page()
        self.pages.addWidget(self._custom_page)

        clock_form = QFormLayout()
        self.clock_edit = QLineEdit()
        default_clock = settings.default_clock_khz
        placeholder = (
            f"default ({default_clock} kHz)" if default_clock is not None else "adapter default"
        )
        self.clock_edit.setPlaceholderText(placeholder)
        clock_form.addRow("Clock speed (kHz):", self.clock_edit)
        layout.addLayout(clock_form)

        self.clone_chip_check = QCheckBox("Clone chip (GD32/AT32/...) instead of genuine STM32F1")
        self.clone_chip_check.setToolTip(
            "Wildcard the CPU identification check for STM32F1-family targets "
            "so a flash-driver-compatible clone can be identified and flashed."
        )
        self.clone_chip_check.toggled.connect(self.state.set_allow_clone_chip)
        layout.addWidget(self.clone_chip_check)

        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        for widget in (self.serial_edit, self.clock_edit, self.custom_path_edit):
            widget.textChanged.connect(self._rebuild_config)
        for spinbox in (self.gpio_chip, self.gpio_swdio, self.gpio_swclk, self.gpio_reset):
            spinbox.valueChanged.connect(self._rebuild_config)
        self.srst_wired.toggled.connect(self._on_srst_toggled)

        self._on_kind_changed(self.kind_combo.currentIndex())
        self._rebuild_config()

    def _build_stock_page(self) -> tuple[QWidget, QLineEdit]:
        page = QWidget()
        form = QFormLayout(page)
        serial_edit = QLineEdit()
        serial_edit.setPlaceholderText("blank = auto")
        form.addRow("Serial number:", serial_edit)
        return page, serial_edit

    def _build_gpio_page(
        self, settings: Settings
    ) -> tuple[QWidget, tuple[QSpinBox, QSpinBox, QSpinBox, QCheckBox, QSpinBox]]:
        page = QWidget()
        form = QFormLayout(page)

        gpio_chip = QSpinBox()
        gpio_chip.setRange(0, 15)
        gpio_chip.setValue(settings.default_gpio_chip)
        form.addRow("GPIO chip:", gpio_chip)

        gpio_swdio = QSpinBox()
        gpio_swdio.setRange(0, _GPIO_PIN_MAX)
        gpio_swdio.setValue(settings.default_gpio_swdio)
        form.addRow("SWDIO pin:", gpio_swdio)

        gpio_swclk = QSpinBox()
        gpio_swclk.setRange(0, _GPIO_PIN_MAX)
        gpio_swclk.setValue(settings.default_gpio_swclk)
        form.addRow("SWCLK pin:", gpio_swclk)

        srst_wired = QCheckBox("SRST is wired")
        form.addRow(srst_wired)

        gpio_reset = QSpinBox()
        gpio_reset.setRange(0, _GPIO_PIN_MAX)
        gpio_reset.setEnabled(False)
        form.addRow("SRST pin:", gpio_reset)

        return page, (gpio_chip, gpio_swdio, gpio_swclk, srst_wired, gpio_reset)

    def _build_custom_page(self) -> tuple[QWidget, QLineEdit]:
        page = QWidget()
        form = QFormLayout(page)
        row = QHBoxLayout()
        path_edit = QLineEdit()
        path_edit.setPlaceholderText("Path to OpenOCD interface config")
        browse_button = QPushButton("Browse…")
        browse_button.clicked.connect(self._browse_custom_cfg)
        row.addWidget(path_edit)
        row.addWidget(browse_button)
        form.addRow("Interface config:", row)
        return page, path_edit

    def _browse_custom_cfg(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, "OpenOCD interface config")
        if path:
            self.custom_path_edit.setText(path)

    def _on_kind_changed(self, _index: int) -> None:
        kind = self.kind_combo.currentData()
        if kind == AdapterKind.RASPBERRY_PI_GPIO:
            self.pages.setCurrentWidget(self._gpio_page)
        elif kind == AdapterKind.CUSTOM:
            self.pages.setCurrentWidget(self._custom_page)
        else:
            self.pages.setCurrentWidget(self._stock_page)
        self._rebuild_config()

    def _on_srst_toggled(self, checked: bool) -> None:
        self.gpio_reset.setEnabled(checked)
        self._rebuild_config()

    def _rebuild_config(self) -> None:
        kind = self.kind_combo.currentData()
        clock_text = self.clock_edit.text().strip()
        clock_khz = int(clock_text) if clock_text else self.state.settings.default_clock_khz

        serial: str | None = None
        custom_cfg: Path | None = None
        gpio_reset: int | None = None

        if kind == AdapterKind.RASPBERRY_PI_GPIO:
            if self.srst_wired.isChecked():
                gpio_reset = self.gpio_reset.value()
        elif kind == AdapterKind.CUSTOM:
            custom_text = self.custom_path_edit.text().strip()
            custom_cfg = Path(custom_text) if custom_text else None
        else:
            serial = self.serial_edit.text().strip() or None

        try:
            config = AdapterConfig(
                kind=kind,
                serial=serial,
                clock_khz=clock_khz,
                gpio_chip=self.gpio_chip.value(),
                gpio_swdio=self.gpio_swdio.value(),
                gpio_swclk=self.gpio_swclk.value(),
                gpio_reset=gpio_reset,
                custom_interface_cfg=custom_cfg,
            )
        except ValueError as exc:
            self.error_label.setText(str(exc))
            return

        self.error_label.setText("")
        self.state.set_adapter_config(config)
