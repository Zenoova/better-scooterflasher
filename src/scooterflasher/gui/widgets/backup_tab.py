"""Backup tab: create a timestamped, hashed recovery backup of the target
currently selected in the sidebar - the GUI equivalent of
``scooterflasher backup``.

Follows the exact same sequence as the CLI command: identify() first and
refuse to proceed if the detected chip doesn't match the target (backup
offers no --force-hardware-mismatch escape hatch, on the CLI or here -
backing up the wrong target's memory under the wrong target's name is a
correctness hazard, not a convenience tradeoff), then halt, read every
region, write_backup(), and read_backup() to validate the result before
reporting success. None of that sequencing is reimplemented locally
beyond the identify-mismatch guard, which is copied verbatim from
cli.commands.backup for parity.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from scooterflasher.backend.base import ProgrammingBackend
from scooterflasher.backend.openocd.backend import OpenOCDBackend
from scooterflasher.config import paths
from scooterflasher.flashops.backup import BackupManifest, read_backup, write_backup
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.log_console import LogConsole
from scooterflasher.gui.workers import CallableWorker, run_callable_in_thread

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


class BackupTab(QWidget):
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
        self._thread: QThread | None = None
        self._worker: CallableWorker | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Backup"))

        self.backup_button = QPushButton("Create backup")
        self.backup_button.clicked.connect(self._on_backup_clicked)
        layout.addWidget(self.backup_button)

        self.log = LogConsole()
        layout.addWidget(self.log)

        state.profile_changed.connect(self._refresh_enabled)
        state.target_changed.connect(self._refresh_enabled)
        self._refresh_enabled()

    def _refresh_enabled(self, *_args: object) -> None:
        ready = self.state.profile is not None and self.state.target is not None
        self.backup_button.setEnabled(ready)

    def _on_backup_clicked(self) -> None:
        profile = self.state.profile
        target = self.state.target
        if profile is None or target is None:
            return

        self.backup_button.setEnabled(False)
        self.log.append_line(f"Backing up {profile.model_id} / {target.id}...")

        def do_backup() -> tuple[Path, BackupManifest]:
            backend = self._backend_factory(self.state)
            try:
                identify_result = backend.identify(target)
                if not identify_result.matches_expected:
                    raise RuntimeError(
                        f"detected chip does not match target {target.id!r}; refusing to back "
                        "up without hardware-mismatch confirmation (not offered for backup: "
                        "run Probe first to confirm what's connected)"
                    )
                backend.halt(target)
                region_data = {r.name: backend.read_memory(target, r) for r in target.regions}
            finally:
                backend.disconnect()

            backup_root = self._backup_root
            if backup_root is None:
                backup_root = paths.backup_dir()
            backup_dir, manifest = write_backup(
                backup_root, profile.model_id, target.id, region_data
            )
            read_backup(backup_dir)  # validate before reporting success
            return backup_dir, manifest

        self._thread, self._worker = run_callable_in_thread(
            do_backup, on_finished=self._on_finished, on_failed=self._on_failed
        )

    def _on_finished(self, result: tuple[Path, BackupManifest]) -> None:
        backup_dir, manifest = result
        self.log.append_line(f"Backup written to {backup_dir}")
        for region, digest in manifest.regions.items():
            self.log.append_line(f"  {region}: {digest}")
        self._refresh_enabled()

    def _on_failed(self, exc: Exception) -> None:
        self.log.append_line(f"Error: {exc}")
        self._refresh_enabled()
