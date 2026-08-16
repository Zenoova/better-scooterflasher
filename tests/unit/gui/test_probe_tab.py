from __future__ import annotations

from scooterflasher.backend.base import ProbeResult
from scooterflasher.backend.errors import BackendConnectionError
from scooterflasher.backend.fake import FakeBackend
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.probe_tab import ProbeTab
from scooterflasher.registry.loader import DeviceRegistry


class _DisconnectedProbeBackend:
    """Mimics OpenOCDBackend.probe() returning connected=False without
    raising - unlike FakeBackend, which always raises when disconnected."""

    def probe(self) -> ProbeResult:
        return ProbeResult(adapter_description="no adapter found", connected=False)

    def identify(self, target: object) -> None:
        raise AssertionError("identify() must not be called when probe() reports disconnected")

    def disconnect(self) -> None:
        pass


def _select_device(state: AppState, model_id: str) -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get(model_id)
    state.set_profile(profile)
    if state.target is None:
        state.set_target(profile.targets[0])


def test_probe_button_disabled_until_device_and_target_selected(qtbot) -> None:
    state = AppState()
    tab = ProbeTab(state)
    qtbot.addWidget(tab)

    assert tab.probe_button.isEnabled() is False

    _select_device(state, "ninebot-g2")
    assert tab.probe_button.isEnabled() is True


def test_probe_success_logs_connection_and_identity(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")

    fake = FakeBackend(chip_id="fake-chip")
    tab = ProbeTab(state, backend_factory=lambda _state: fake)
    qtbot.addWidget(tab)

    tab.probe_button.click()
    qtbot.waitUntil(lambda: tab.probe_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "connected:        True" in text
    assert "detected chip id: fake-chip" in text
    assert "matches expected: True" in text


def test_probe_failure_logs_the_error(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")

    fake = FakeBackend(fail_on={"probe": BackendConnectionError("no adapter found")})
    tab = ProbeTab(state, backend_factory=lambda _state: fake)
    qtbot.addWidget(tab)

    tab.probe_button.click()
    qtbot.waitUntil(lambda: tab.probe_button.isEnabled(), timeout=2000)

    assert "Error:" in tab.log.toPlainText()
    assert "no adapter found" in tab.log.toPlainText()


def test_disconnected_probe_skips_identify(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")

    fake = _DisconnectedProbeBackend()
    tab = ProbeTab(state, backend_factory=lambda _state: fake)
    qtbot.addWidget(tab)

    tab.probe_button.click()
    qtbot.waitUntil(lambda: tab.probe_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "connected:        False" in text
    assert "detected chip id" not in text
