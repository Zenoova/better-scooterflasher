"""Catalog tab: browse the bundled per-model firmware tree and download a
selected version into the local cache - the GUI equivalent of
`scooterflasher catalogs list` / `scooterflasher catalogs download`.

Reuses CatalogService (via AppState, shared with the CLI) for both
listing and downloading; the tree is a straight rendering of
CatalogService.load_all(), never a locally-maintained copy. Downloads
run off the UI thread since they're network I/O with mirror fallback and
sha256 verification that can take a while for a large firmware image.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QHeaderView,
    QLabel,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scooterflasher.domain.enums import FirmwareKind
from scooterflasher.gui.formatting import catalog_entry_label, firmware_version_label
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.log_console import LogConsole
from scooterflasher.gui.workers import CallableWorker, run_callable_in_thread

_SELECTION_ROLE = Qt.ItemDataRole.UserRole


class CatalogTab(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._thread: QThread | None = None
        self._worker: CallableWorker | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Firmware catalog"))

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Model / Version", "Detail"])
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self._refresh_download_enabled)
        layout.addWidget(self.tree)

        self.download_button = QPushButton("Download selected version")
        self.download_button.setEnabled(False)
        self.download_button.clicked.connect(self._on_download_clicked)
        layout.addWidget(self.download_button)

        self.log = LogConsole()
        layout.addWidget(self.log)

        self.refresh()

    def refresh(self) -> None:
        self.tree.clear()
        catalogs = self.state.catalog_service.load_all()
        for model_id in sorted(catalogs):
            catalog = catalogs[model_id]
            model_item = QTreeWidgetItem([catalog_entry_label(model_id, catalog), ""])
            for entry in catalog.versions:
                label = firmware_version_label(entry.kind.value, entry.version, entry.urls)
                version_item = QTreeWidgetItem([label, entry.sha256 or "no sha256 on file"])
                version_item.setData(0, _SELECTION_ROLE, (model_id, entry.kind, entry.version))
                model_item.addChild(version_item)
            self.tree.addTopLevelItem(model_item)
        self.tree.expandAll()
        self._refresh_download_enabled()

    def _selected_version(self) -> tuple[str, FirmwareKind, str] | None:
        items = self.tree.selectedItems()
        if not items:
            return None
        value = items[0].data(0, _SELECTION_ROLE)
        return value if value is not None else None

    def _refresh_download_enabled(self) -> None:
        self.download_button.setEnabled(self._selected_version() is not None)

    def _on_download_clicked(self) -> None:
        selection = self._selected_version()
        if selection is None:
            return
        model_id, kind, version = selection

        self.download_button.setEnabled(False)
        self.log.append_line(f"Downloading {model_id} {kind.value} {version}...")

        def do_download() -> Path:
            return self.state.catalog_service.download(model_id, kind, version)

        self._thread, self._worker = run_callable_in_thread(
            do_download, on_finished=self._on_finished, on_failed=self._on_failed
        )

    def _on_finished(self, path: Path) -> None:
        self.log.append_line(f"Saved to {path}")
        self._refresh_download_enabled()

    def _on_failed(self, exc: Exception) -> None:
        self.log.append_line(f"Error: {exc}")
        self._refresh_download_enabled()
