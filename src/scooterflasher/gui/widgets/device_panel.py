"""Device/target selection: search-as-you-type over the registry, then a
target dropdown scoped to whatever the selected profile actually has -
the GUI equivalent of the CLI wizard's fuzzy device/target pickers.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scooterflasher.domain.models import ScooterProfile
from scooterflasher.gui.formatting import device_choice_label, target_choice_label
from scooterflasher.gui.state import AppState

_MODEL_ID_ROLE = Qt.ItemDataRole.UserRole


class DevicePanel(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._profiles: list[ScooterProfile] = sorted(state.registry, key=lambda p: p.model_id)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Device"))

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search model id, name, or manufacturer…")
        self.search.textChanged.connect(self._on_search_changed)
        layout.addWidget(self.search)

        self.device_list = QListWidget()
        self.device_list.currentItemChanged.connect(self._on_device_selected)
        layout.addWidget(self.device_list)

        layout.addWidget(QLabel("Target"))
        self.target_combo = QComboBox()
        self.target_combo.currentIndexChanged.connect(self._on_target_selected)
        layout.addWidget(self.target_combo)

        self._populate_device_list(self._profiles)

    def _populate_device_list(self, profiles: list[ScooterProfile]) -> None:
        self.device_list.clear()
        for profile in profiles:
            item = QListWidgetItem(device_choice_label(profile))
            item.setData(_MODEL_ID_ROLE, profile.model_id)
            self.device_list.addItem(item)

    def _on_search_changed(self, text: str) -> None:
        needle = text.strip().lower()
        if not needle:
            self._populate_device_list(self._profiles)
            return
        filtered = [p for p in self._profiles if needle in device_choice_label(p).lower()]
        self._populate_device_list(filtered)

    def _on_device_selected(self, current: QListWidgetItem | None, _previous: object) -> None:
        if current is None:
            self.state.set_profile(None)
            self.target_combo.clear()
            return
        model_id = current.data(_MODEL_ID_ROLE)
        profile = self.state.registry.get(model_id)
        self.state.set_profile(profile)
        self._refresh_targets(profile)

    def _refresh_targets(self, profile: ScooterProfile) -> None:
        self.target_combo.blockSignals(True)
        self.target_combo.clear()
        for target in profile.targets:
            self.target_combo.addItem(target_choice_label(target), target.id)
        self.target_combo.blockSignals(False)
        if len(profile.targets) == 1:
            self.target_combo.setCurrentIndex(0)
            self.state.set_target(profile.targets[0])

    def _on_target_selected(self, index: int) -> None:
        if index < 0 or self.state.profile is None:
            return
        target_id = self.target_combo.itemData(index)
        target = next(t for t in self.state.profile.targets if t.id == target_id)
        self.state.set_target(target)
