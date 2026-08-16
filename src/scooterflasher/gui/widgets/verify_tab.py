"""Verify tab: check current target memory against selected firmware
without erasing anything - the GUI equivalent of ``scooterflasher
verify``.

Firmware selection is the shared WriteSelector widget; resolving those
selections into bytes (a local read or a catalog download) and the
verify_memory() calls themselves both happen off the UI thread, in the
same background callable, since both can block.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from scooterflasher.backend.base import ProgrammingBackend
from scooterflasher.backend.openocd.backend import OpenOCDBackend
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.log_console import LogConsole
from scooterflasher.gui.widgets.write_selector import WriteSelector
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


class VerifyTab(QWidget):
    def __init__(
        self,
        state: AppState,
        parent: QWidget | None = None,
        *,
        backend_factory: BackendFactory = _default_backend_factory,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self._backend_factory = backend_factory
        self._thread: QThread | None = None
        self._worker: CallableWorker | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Verify"))

        self.selector = WriteSelector(state)
        layout.addWidget(self.selector)

        self.verify_button = QPushButton("Verify")
        self.verify_button.clicked.connect(self._on_verify_clicked)
        layout.addWidget(self.verify_button)

        self.log = LogConsole()
        layout.addWidget(self.log)

        state.profile_changed.connect(self._refresh_enabled)
        state.target_changed.connect(self._refresh_enabled)
        self._refresh_enabled()

    def _refresh_enabled(self, *_args: object) -> None:
        ready = self.state.profile is not None and self.state.target is not None
        self.verify_button.setEnabled(ready)

    def _on_verify_clicked(self) -> None:
        profile = self.state.profile
        target = self.state.target
        if profile is None or target is None:
            return

        selections = self.selector.selections()
        if not selections:
            self.log.append_line("Error: select at least one region to verify against")
            return

        self.verify_button.setEnabled(False)
        self.log.append_line(f"Verifying {profile.model_id} / {target.id}...")

        catalog_service = self.state.catalog_service

        def do_verify() -> dict[str, bool]:
            writes = [s.resolve(profile.model_id, catalog_service) for s in selections]
            backend = self._backend_factory(self.state)
            results: dict[str, bool] = {}
            try:
                backend.identify(target)
                for write in writes:
                    region = target.region(write.region_name)
                    results[write.region_name] = backend.verify_memory(target, region, write.data)
            finally:
                backend.disconnect()
            return results

        self._thread, self._worker = run_callable_in_thread(
            do_verify, on_finished=self._on_finished, on_failed=self._on_failed
        )

    def _on_finished(self, results: dict[str, bool]) -> None:
        for region, ok in results.items():
            self.log.append_line(f"{'OK  ' if ok else 'FAIL'}  {region}")
        self.verify_button.setEnabled(True)

    def _on_failed(self, exc: Exception) -> None:
        self.log.append_line(f"Error: {exc}")
        self.verify_button.setEnabled(True)
