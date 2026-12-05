"""Top-level window: a persistent sidebar (device + adapter selection,
shared by every tab through AppState) next to a tab per workflow stage.

Every tab is constructed with the same AppState instance, so selecting a
device/target/adapter once in the sidebar is immediately visible to
every tab - there is no per-tab copy of that selection to keep in sync.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.adapter_panel import AdapterPanel
from scooterflasher.gui.widgets.backup_tab import BackupTab
from scooterflasher.gui.widgets.catalog_tab import CatalogTab
from scooterflasher.gui.widgets.device_panel import DevicePanel
from scooterflasher.gui.widgets.doctor_tab import DoctorTab
from scooterflasher.gui.widgets.plan_flash_tab import PlanFlashTab
from scooterflasher.gui.widgets.probe_tab import ProbeTab
from scooterflasher.gui.widgets.restore_tab import RestoreTab
from scooterflasher.gui.widgets.verify_tab import VerifyTab

_SIDEBAR_MAX_WIDTH = 360


def _scrollable(widget: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidget(widget)
    scroll.setWidgetResizable(True)
    return scroll


class MainWindow(QMainWindow):
    def __init__(self, state: AppState | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state if state is not None else AppState()
        self.setWindowTitle("Better ScooterFlasher")

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)

        sidebar = QWidget()
        sidebar.setMaximumWidth(_SIDEBAR_MAX_WIDTH)
        sidebar_layout = QVBoxLayout(sidebar)
        self.device_panel = DevicePanel(self.state)
        self.adapter_panel = AdapterPanel(self.state)
        sidebar_layout.addWidget(self.device_panel)
        sidebar_layout.addWidget(self.adapter_panel)
        sidebar_layout.addStretch(1)
        root_layout.addWidget(_scrollable(sidebar))

        self.doctor_tab = DoctorTab()
        self.probe_tab = ProbeTab(self.state)
        self.catalog_tab = CatalogTab(self.state)
        self.backup_tab = BackupTab(self.state)
        self.plan_flash_tab = PlanFlashTab(self.state)
        self.verify_tab = VerifyTab(self.state)
        self.restore_tab = RestoreTab(self.state)

        self.tabs = QTabWidget()
        self.tabs.addTab(_scrollable(self.doctor_tab), "Doctor")
        self.tabs.addTab(_scrollable(self.probe_tab), "Probe")
        self.tabs.addTab(_scrollable(self.catalog_tab), "Catalog")
        self.tabs.addTab(_scrollable(self.backup_tab), "Backup")
        self.tabs.addTab(_scrollable(self.plan_flash_tab), "Plan && Flash")
        self.tabs.addTab(_scrollable(self.verify_tab), "Verify")
        self.tabs.addTab(_scrollable(self.restore_tab), "Restore")
        root_layout.addWidget(self.tabs, stretch=1)
