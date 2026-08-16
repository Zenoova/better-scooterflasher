"""Plan & Flash tab: build a FlashPlan from a firmware selection and
userdata changes, require every confirmation the plan asks for, then run
it through the exact same FlashOperation state machine the CLI's
``scooterflasher flash`` command drives.

No plan-building or confirmation logic is reimplemented here beyond
gathering form fields into a FlashOptions and calling build_plan() -
the same function the CLI calls. What "nothing to do" means is checked
against the combined firmware-selection + userdata-change surface (matching
cli._wizard.pick_flash_options, which lets a user combine both in one
pass) rather than the plain CLI flag check in cli.commands.flash (which
treats a bare --serial-number with no --write/--mass-erase as "nothing
specified" and falls back to the wizard) - the GUI has no separate wizard
to fall back to, so its own form is already that combined surface.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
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
from scooterflasher.flashops.state_machine import FlashOperation, FlashOperationFailed
from scooterflasher.gui.formatting import (
    confirmation_description,
    plan_summary_lines,
    report_summary_lines,
)
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.log_console import LogConsole
from scooterflasher.gui.widgets.write_selector import WriteSelector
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


class PlanFlashTab(QWidget):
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
        self._flash_thread: QThread | None = None
        self._flash_worker: FlashWorker | None = None
        self._confirmation_checks: dict[str, QCheckBox] = {}

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Plan & Flash"))

        self.selector = WriteSelector(state)
        layout.addWidget(self.selector)

        options_form = QFormLayout()
        self.mass_erase_check = QCheckBox("Erase the whole target, not just written regions")
        options_form.addRow(self.mass_erase_check)
        self.skip_backup_check = QCheckBox("Skip the pre-write backup (not recommended)")
        options_form.addRow(self.skip_backup_check)
        self.force_mismatch_check = QCheckBox("Proceed even if the detected chip doesn't match")
        options_form.addRow(self.force_mismatch_check)
        self.serial_edit = QLineEdit()
        self.serial_edit.setPlaceholderText("unchanged")
        options_form.addRow("Serial number:", self.serial_edit)
        self.activation_combo = QComboBox()
        self.activation_combo.addItem("Unchanged", None)
        self.activation_combo.addItem("Activated", True)
        self.activation_combo.addItem("Deactivated", False)
        options_form.addRow("Activation:", self.activation_combo)
        self.mileage_edit = QLineEdit()
        self.mileage_edit.setPlaceholderText("unchanged (km)")
        options_form.addRow("Mileage (km):", self.mileage_edit)
        self.extract_uid_check = QCheckBox(
            "Extract the chip's factory UID into the userdata (STM32F1 only)"
        )
        options_form.addRow(self.extract_uid_check)
        layout.addLayout(options_form)

        self.build_plan_button = QPushButton("Build plan")
        self.build_plan_button.clicked.connect(self._on_build_plan_clicked)
        layout.addWidget(self.build_plan_button)

        self.plan_view = LogConsole()
        layout.addWidget(self.plan_view)

        layout.addWidget(QLabel("Required confirmations"))
        self.confirmations_layout = QVBoxLayout()
        layout.addLayout(self.confirmations_layout)

        self.flash_button = QPushButton("Flash")
        self.flash_button.setEnabled(False)
        self.flash_button.clicked.connect(self._on_flash_clicked)
        layout.addWidget(self.flash_button)

        self.log = LogConsole()
        layout.addWidget(self.log)

        state.profile_changed.connect(self._refresh_enabled)
        state.target_changed.connect(self._refresh_enabled)
        self._refresh_enabled()

    def _refresh_enabled(self, *_args: object) -> None:
        ready = self.state.profile is not None and self.state.target is not None
        self.build_plan_button.setEnabled(ready)
        self.flash_button.setEnabled(False)
        self._plan = None
        self._options = None
        self._clear_confirmations()
        self.plan_view.clear_log()

        target = self.state.target
        uid_supported = target is not None and target.mcu.family == "STM32F1"
        self.extract_uid_check.setEnabled(uid_supported)
        if not uid_supported:
            self.extract_uid_check.setChecked(False)

    def _clear_confirmations(self) -> None:
        for checkbox in self._confirmation_checks.values():
            self.confirmations_layout.removeWidget(checkbox)
            checkbox.deleteLater()
        self._confirmation_checks.clear()

    def _on_build_plan_clicked(self) -> None:
        profile = self.state.profile
        target = self.state.target
        if profile is None or target is None:
            return

        selections = self.selector.selections()
        mass_erase = self.mass_erase_check.isChecked()
        skip_backup = self.skip_backup_check.isChecked()
        force_mismatch = self.force_mismatch_check.isChecked()
        serial_text = self.serial_edit.text().strip()
        activation = self.activation_combo.currentData()
        mileage_text = self.mileage_edit.text().strip()
        extract_uid = self.extract_uid_check.isChecked()

        nothing_specified = (
            not selections
            and not mass_erase
            and not serial_text
            and activation is None
            and not mileage_text
            and not extract_uid
        )
        if nothing_specified:
            self.plan_view.append_line(
                "Error: select firmware, enable mass erase, or set a userdata change"
            )
            return

        mileage_km: float | None = None
        if mileage_text:
            try:
                mileage_km = float(mileage_text)
            except ValueError:
                self.plan_view.append_line("Error: mileage must be a number")
                return

        self.build_plan_button.setEnabled(False)
        self.flash_button.setEnabled(False)
        self._clear_confirmations()
        self.plan_view.clear_log()
        self.plan_view.append_line("Building plan...")

        catalog_service = self.state.catalog_service

        def do_build() -> tuple[FlashPlan, FlashOptions]:
            writes = tuple(s.resolve(profile.model_id, catalog_service) for s in selections)
            options = FlashOptions(
                writes=writes,
                mass_erase=mass_erase,
                skip_backup=skip_backup,
                force_hardware_mismatch=force_mismatch,
                serial_number=serial_text or None,
                activation=activation,
                mileage_km=mileage_km,
                extract_uid=extract_uid,
            )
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
        self.flash_button.setEnabled(True)

    def _on_plan_failed(self, exc: Exception) -> None:
        self.plan_view.append_line(f"Error: {exc}")
        self.build_plan_button.setEnabled(True)

    def _on_flash_clicked(self) -> None:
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
                "Error: check every required confirmation before flashing: " + ", ".join(missing)
            )
            return

        confirmed = frozenset(self._plan.confirmations_required)
        plan = self._plan
        options = self._options
        backup_root = self._backup_root if self._backup_root is not None else paths.backup_dir()

        self.flash_button.setEnabled(False)
        self.build_plan_button.setEnabled(False)
        self.log.append_line("Flashing...")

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

        self._flash_thread, self._flash_worker = run_flash_operation_in_thread(
            build_operation,
            on_stage=self.log.log_stage,
            on_finished=self._on_flash_finished,
            on_failed=self._on_flash_failed,
        )

    def _on_flash_finished(self, report: OperationReport) -> None:
        self._disconnect_active_backend()
        for line in report_summary_lines(report):
            self.log.append_line(line)
        self.flash_button.setEnabled(True)
        self.build_plan_button.setEnabled(True)

    def _on_flash_failed(self, exc: FlashOperationFailed, report: OperationReport) -> None:
        self._disconnect_active_backend()
        self.log.append_line(f"Error: {exc}")
        for line in report_summary_lines(report):
            self.log.append_line(line)
        self.flash_button.setEnabled(True)
        self.build_plan_button.setEnabled(True)

    def _disconnect_active_backend(self) -> None:
        if self._active_backend is not None:
            self._active_backend.disconnect()
            self._active_backend = None
