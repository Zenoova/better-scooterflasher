"""Doctor tab: runs the exact same environment checks as ``scooterflasher
doctor`` (scooterflasher.diagnostics.run_checks) so the GUI never has its
own, possibly-divergent idea of what "healthy" means.

Checks are all local (Python version, PATH lookups, directory creation)
with no network or subprocess I/O, so this runs synchronously on the UI
thread rather than going through the QThread worker plumbing used for
hardware/network operations elsewhere in the GUI.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from scooterflasher.diagnostics import run_checks


class DoctorTab(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Doctor"))

        self.run_button = QPushButton("Run checks")
        self.run_button.clicked.connect(self.run)
        layout.addWidget(self.run_button)

        self.status_label = QLabel("Not run yet")
        layout.addWidget(self.status_label)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Check", "Status", "Detail"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.table)

        self.run()

    def run(self) -> None:
        checks = run_checks()
        self.table.setRowCount(len(checks))
        for row, check in enumerate(checks):
            self.table.setItem(row, 0, QTableWidgetItem(check.name))
            self.table.setItem(row, 1, QTableWidgetItem("OK" if check.ok else "FAIL"))
            self.table.setItem(row, 2, QTableWidgetItem(check.detail))

        all_ok = all(check.ok for check in checks)
        self.status_label.setText("All checks passed" if all_ok else "Some checks failed")
