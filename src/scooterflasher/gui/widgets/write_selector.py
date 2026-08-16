"""Per-region firmware picker: for each region on the currently selected
target, choose nothing, a local file, or a cataloged version - shared by
the Plan/Flash and Verify tabs so both offer the exact same picking UI
instead of each reimplementing it.

Only produces RegionSelection values (region + a source, not yet read
from disk or downloaded); resolving a selection into actual bytes is the
caller's job, done off the UI thread, since a catalog selection implies
a network download.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from scooterflasher.catalog.models import ModelFirmwareCatalog
from scooterflasher.domain.models import Target
from scooterflasher.gui.formatting import firmware_version_label
from scooterflasher.gui.state import AppState
from scooterflasher.gui.write_resolution import RegionSelection

_NONE, _LOCAL, _CATALOG = "none", "local", "catalog"


class _RegionRow(QWidget):
    def __init__(
        self, region_name: str, catalog: ModelFirmwareCatalog | None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.region_name = region_name

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.source_combo = QComboBox()
        self.source_combo.addItem("None", _NONE)
        self.source_combo.addItem("Local file", _LOCAL)
        if catalog is not None and catalog.versions:
            self.source_combo.addItem("Catalog", _CATALOG)
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        layout.addWidget(self.source_combo)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack)

        self._empty_page = QWidget()
        self.stack.addWidget(self._empty_page)

        self._local_page, self.path_edit = self._build_local_page()
        self.stack.addWidget(self._local_page)

        self.version_combo: QComboBox | None = None
        self._catalog_page: QWidget | None = None
        if catalog is not None and catalog.versions:
            self._catalog_page, self.version_combo = self._build_catalog_page(catalog)
            self.stack.addWidget(self._catalog_page)

        self.stack.setCurrentWidget(self._empty_page)

    def _build_local_page(self) -> tuple[QWidget, QLineEdit]:
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        path_edit = QLineEdit()
        path_edit.setPlaceholderText("Path to firmware file")
        browse_button = QPushButton("Browse…")
        browse_button.clicked.connect(lambda: self._browse(path_edit))
        row.addWidget(path_edit)
        row.addWidget(browse_button)
        return page, path_edit

    def _browse(self, path_edit: QLineEdit) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, "Firmware file")
        if path:
            path_edit.setText(path)

    def _build_catalog_page(self, catalog: ModelFirmwareCatalog) -> tuple[QWidget, QComboBox]:
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        combo = QComboBox()
        for entry in catalog.versions:
            label = firmware_version_label(entry.kind.value, entry.version, entry.urls)
            combo.addItem(label, (entry.kind, entry.version))
        row.addWidget(combo)
        return page, combo

    def _on_source_changed(self, _index: int) -> None:
        source = self.source_combo.currentData()
        if source == _LOCAL:
            self.stack.setCurrentWidget(self._local_page)
        elif source == _CATALOG and self._catalog_page is not None:
            self.stack.setCurrentWidget(self._catalog_page)
        else:
            self.stack.setCurrentWidget(self._empty_page)

    def selection(self) -> RegionSelection | None:
        source = self.source_combo.currentData()
        if source == _LOCAL:
            text = self.path_edit.text().strip()
            if not text:
                return None
            return RegionSelection(self.region_name, local_path=Path(text))
        if source == _CATALOG and self.version_combo is not None:
            data = self.version_combo.currentData()
            if data is None:
                return None
            kind, version = data
            return RegionSelection(self.region_name, catalog_kind=kind, catalog_version=version)
        return None


class WriteSelector(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._rows: dict[str, _RegionRow] = {}

        outer = QVBoxLayout(self)
        outer.addWidget(QLabel("Firmware selection"))
        self.form = QFormLayout()
        outer.addLayout(self.form)

        state.target_changed.connect(lambda _target: self.rebuild())
        self.rebuild()

    def rebuild(self) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)
        self._rows.clear()

        target: Target | None = self.state.target
        if target is None:
            return

        catalog = self._catalog_for_current_profile()
        for region in target.regions:
            row = _RegionRow(region.name, catalog)
            self.form.addRow(region.name, row)
            self._rows[region.name] = row

    def _catalog_for_current_profile(self) -> ModelFirmwareCatalog | None:
        profile = self.state.profile
        if profile is None:
            return None
        return self.state.catalog_service.load_all().get(profile.model_id)

    def selections(self) -> list[RegionSelection]:
        return [s for row in self._rows.values() if (s := row.selection()) is not None]
