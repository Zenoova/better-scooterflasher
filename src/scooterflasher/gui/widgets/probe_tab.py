"""Probe tab: read-only connectivity/identity check against the profile,
target, and adapter currently selected in the sidebar (DevicePanel +
AdapterPanel) - the GUI equivalent of ``scooterflasher probe``.

Talks to the exact same ProgrammingBackend.probe()/identify() contract
the CLI command uses; no probe-specific logic lives here beyond wiring
the sidebar selection to a backend call and rendering the result. Runs
off the UI thread since an OpenOCD subprocess call can block for up to
its configured timeout.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QThread
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from scooterflasher.backend.base import IdentifyResult, ProbeResult, ProgrammingBackend
from scooterflasher.backend.openocd.backend import OpenOCDBackend
from scooterflasher.flashops.userdata_read import UserDataUnavailableError, read_esc_userdata
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.log_console import LogConsole
from scooterflasher.gui.workers import CallableWorker, run_callable_in_thread
from scooterflasher.userdata.esc import EscUserData

_DEFAULT_OPENOCD_PATH = "openocd"
_DEFAULT_TIMEOUT_SECONDS = 60.0

BackendFactory = Callable[[AppState], ProgrammingBackend]


def _default_backend_factory(state: AppState) -> ProgrammingBackend:
    return OpenOCDBackend(
        adapter_config=state.adapter_config,
        openocd_path=_DEFAULT_OPENOCD_PATH,
        timeout=_DEFAULT_TIMEOUT_SECONDS,
        allow_clone_chip=state.allow_clone_chip,
    )


class ProbeTab(QWidget):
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
        layout.addWidget(QLabel("Probe"))

        self.probe_button = QPushButton("Probe")
        self.probe_button.clicked.connect(self._on_probe_clicked)
        layout.addWidget(self.probe_button)

        self.log = LogConsole()
        layout.addWidget(self.log)

        state.profile_changed.connect(self._refresh_enabled)
        state.target_changed.connect(self._refresh_enabled)
        self._refresh_enabled()

    def _refresh_enabled(self, *_args: object) -> None:
        ready = self.state.profile is not None and self.state.target is not None
        self.probe_button.setEnabled(ready)

    def _on_probe_clicked(self) -> None:
        profile = self.state.profile
        target = self.state.target
        if profile is None or target is None:
            return

        adapter_config = self.state.adapter_config
        self.probe_button.setEnabled(False)
        self.log.append_line(
            f"Probing {profile.model_id} / {target.id} via {adapter_config.kind.value}..."
        )

        rule = profile.serial_number_rule
        has_userdata_rule = rule is not None and rule.target_id == target.id

        def do_probe() -> tuple[ProbeResult, IdentifyResult | None, EscUserData | None, str | None]:
            backend = self._backend_factory(self.state)
            userdata_result: EscUserData | None = None
            userdata_error: str | None = None
            try:
                probe_result = backend.probe()
                identify_result = backend.identify(target) if probe_result.connected else None
                if identify_result is not None and has_userdata_rule:
                    try:
                        userdata_result = read_esc_userdata(backend, profile, target)
                    except UserDataUnavailableError as exc:
                        userdata_error = str(exc)
            finally:
                backend.disconnect()
            return probe_result, identify_result, userdata_result, userdata_error

        self._thread, self._worker = run_callable_in_thread(
            do_probe, on_finished=self._on_finished, on_failed=self._on_failed
        )

    def _on_finished(
        self, result: tuple[ProbeResult, IdentifyResult | None, EscUserData | None, str | None]
    ) -> None:
        probe_result, identify_result, userdata_result, userdata_error = result
        self.log.append_line(f"connected:        {probe_result.connected}")
        self.log.append_line(f"adapter info:     {probe_result.adapter_description}")
        if identify_result is not None:
            self.log.append_line(f"detected chip id: {identify_result.detected_chip_id}")
            self.log.append_line(f"matches expected: {identify_result.matches_expected}")
        if userdata_result is not None:
            self.log.append_line(f"serial number:    {userdata_result.serial}")
            self.log.append_line(f"total mileage:    {userdata_result.mileage_km} km")
            self.log.append_line(f"activated:        {userdata_result.activated}")
            self.log.append_line(f"uid:              {userdata_result.uid.hex()}")
        elif userdata_error is not None:
            self.log.append_line(f"userdata:         unavailable ({userdata_error})")
        self.probe_button.setEnabled(True)

    def _on_failed(self, exc: Exception) -> None:
        self.log.append_line(f"Error: {exc}")
        self.probe_button.setEnabled(True)
