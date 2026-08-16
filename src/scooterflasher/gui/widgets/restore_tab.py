"""Restore tab: restore a compatible backup through the exact same
FlashOperation state machine and safeguards used for flashing - the GUI
equivalent of ``scooterflasher restore``.

Region filtering (the CLI's --region flag) is not exposed yet; a restore
here always restores every region present in the chosen backup, which is
also what the CLI does when --region is omitted (its default and by far
the common case).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from scooterflasher.backend.base import ProgrammingBackend
from scooterflasher.backend.openocd.backend import OpenOCDBackend
from scooterflasher.config import paths
from scooterflasher.flashops.plan import FlashOptions, FlashPlan, build_plan
from scooterflasher.flashops.report import OperationReport, StageResult
from scooterflasher.flashops.restore import build_restore_options
from scooterflasher.flashops.state_machine import FlashOperation, FlashOperationFailed
from scooterflasher.gui.formatting import (
    confirmation_description,
    plan_summary_lines,
    report_summary_lines,
)
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.log_console import LogConsole
from scooterflasher.gui.workers import (
    CallableWorker,
    FlashWorker,
    run_callable_in_thread,
    run_flash_operation_in_thread,
)

_DEFAULT_OPENOCD_PATH = "openocd"
_DEFAULT_TIMEOUT_SECONDS = 60.0

# Duplicated from probe_tab.BackendFactory rather than imported from it -
# these are sibling widgets, not layered on each other.
BackendFactory = Callable[[AppState], ProgrammingBackend]


def _default_backend_factory(state: AppState) -> ProgrammingBackend:
    return OpenOCDBackend(
        adapter_config=state.adapter_config,
        openocd_path=_DEFAULT_OPENOCD_PATH,
        timeout=_DEFAULT_TIMEOUT_SECONDS,
        allow_clone_chip=state.allow_clone_chip,
    )


class RestoreTab(QWidget):
    def __init__(
        self,
        state: AppState,
        parent: QWidget | None = None,
        *,
        backend_factory: BackendFactory = _default_backend_factory,
        backup_root: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self._backend_factory = backend_factory
        self._backup_root = backup_root
        self._plan: FlashPlan | None = None
        self._options: FlashOptions | None = None
        self._active_backend: ProgrammingBackend | None = None
        self._build_thread: QThread | None = None
        self._build_worker: CallableWorker | None = None
        self._restore_thread: QThread | None = None
        self._restore_worker: FlashWorker | None = None
        self._confirmation_checks: dict[str, QCheckBox] = {}

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Restore"))

        backup_row = QHBoxLayout()
        self.backup_dir_edit = QLineEdit()
        self.backup_dir_edit.setPlaceholderText("Path to a backup produced by Backup")
        browse_button = QPushButton("Browse…")
        browse_button.clicked.connect(self._browse_backup_dir)
        backup_row.addWidget(self.backup_dir_edit)
        backup_row.addWidget(browse_button)
        layout.addLayout(backup_row)

        self.build_plan_button = QPushButton("Build plan")
        self.build_plan_button.clicked.connect(self._on_build_plan_clicked)
        layout.addWidget(self.build_plan_button)

        self.plan_view = LogConsole()
        layout.addWidget(self.plan_view)

        layout.addWidget(QLabel("Required confirmations"))
        self.confirmations_layout = QVBoxLayout()
        layout.addLayout(self.confirmations_layout)

        self.restore_button = QPushButton("Restore")
        self.restore_button.setEnabled(False)
        self.restore_button.clicked.connect(self._on_restore_clicked)
        layout.addWidget(self.restore_button)

        self.log = LogConsole()
        layout.addWidget(self.log)

        state.profile_changed.connect(self._refresh_enabled)
        state.target_changed.connect(self._refresh_enabled)
        self._refresh_enabled()

    def _refresh_enabled(self, *_args: object) -> None:
        ready = self.state.profile is not None and self.state.target is not None
        self.build_plan_button.setEnabled(ready)
        self.restore_button.setEnabled(False)
        self._plan = None
        self._options = None
        self._clear_confirmations()
        self.plan_view.clear_log()

    def _clear_confirmations(self) -> None:
        for checkbox in self._confirmation_checks.values():
            self.confirmations_layout.removeWidget(checkbox)
            checkbox.deleteLater()
        self._confirmation_checks.clear()

    def _browse_backup_dir(self) -> None:
        start_dir = self._backup_root if self._backup_root is not None else paths.backup_dir()
        chosen = QFileDialog.getExistingDirectory(self, "Backup directory", str(start_dir))
        if chosen:
            self.backup_dir_edit.setText(chosen)

    def _on_build_plan_clicked(self) -> None:
        profile = self.state.profile
        target = self.state.target
        if profile is None or target is None:
            return

        backup_dir_text = self.backup_dir_edit.text().strip()
        if not backup_dir_text:
            self.plan_view.append_line("Error: choose a backup directory")
            return
        backup_dir = Path(backup_dir_text)

        self.build_plan_button.setEnabled(False)
        self.restore_button.setEnabled(False)
        self._clear_confirmations()
        self.plan_view.clear_log()
        self.plan_view.append_line("Building plan...")

        def do_build() -> tuple[FlashPlan, FlashOptions]:
            options = build_restore_options(backup_dir, target)
            plan = build_plan(profile, target, options)
            return plan, options

        self._build_thread, self._build_worker = run_callable_in_thread(
            do_build, on_finished=self._on_plan_built, on_failed=self._on_plan_failed
        )

    def _on_plan_built(self, result: tuple[FlashPlan, FlashOptions]) -> None:
        plan, options = result
        self._plan = plan
        self._options = options
        self.plan_view.clear_log()
        for line in plan_summary_lines(plan):
            self.plan_view.append_line(line)
        for token in plan.confirmations_required:
            checkbox = QCheckBox(f"[{token}] {confirmation_description(token)}")
            self._confirmation_checks[token] = checkbox
            self.confirmations_layout.addWidget(checkbox)
        self.build_plan_button.setEnabled(True)
        self.restore_button.setEnabled(True)

    def _on_plan_failed(self, exc: Exception) -> None:
        self.plan_view.append_line(f"Error: {exc}")
        self.build_plan_button.setEnabled(True)

    def _on_restore_clicked(self) -> None:
        profile = self.state.profile
        target = self.state.target
        if profile is None or target is None or self._plan is None or self._options is None:
            return

        missing = [
            token
            for token in self._plan.confirmations_required
            if not self._confirmation_checks[token].isChecked()
        ]
        if missing:
            self.log.append_line(
                "Error: check every required confirmation before restoring: " + ", ".join(missing)
            )
            return

        confirmed = frozenset(self._plan.confirmations_required)
        plan = self._plan
        options = self._options
        backup_root = self._backup_root if self._backup_root is not None else paths.backup_dir()

        self.restore_button.setEnabled(False)
        self.build_plan_button.setEnabled(False)
        self.log.append_line("Restoring...")

        def build_operation(on_stage: Callable[[StageResult], None]) -> FlashOperation:
            backend = self._backend_factory(self.state)
            self._active_backend = backend
            return FlashOperation(
                backend,
                profile,
                target,
                plan,
                options,
                backup_root=backup_root,
                confirmed=confirmed,
                on_stage=on_stage,
            )

        self._restore_thread, self._restore_worker = run_flash_operation_in_thread(
            build_operation,
            on_stage=self.log.log_stage,
            on_finished=self._on_restore_finished,
            on_failed=self._on_restore_failed,
        )

    def _on_restore_finished(self, report: OperationReport) -> None:
        self._disconnect_active_backend()
        for line in report_summary_lines(report):
            self.log.append_line(line)
        self.restore_button.setEnabled(True)
        self.build_plan_button.setEnabled(True)

    def _on_restore_failed(self, exc: FlashOperationFailed, report: OperationReport) -> None:
        self._disconnect_active_backend()
        self.log.append_line(f"Error: {exc}")
        for line in report_summary_lines(report):
            self.log.append_line(line)
        self.restore_button.setEnabled(True)
        self.build_plan_button.setEnabled(True)

    def _disconnect_active_backend(self) -> None:
        if self._active_backend is not None:
            self._active_backend.disconnect()
            self._active_backend = None
