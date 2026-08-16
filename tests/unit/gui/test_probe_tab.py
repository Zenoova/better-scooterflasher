from __future__ import annotations

from scooterflasher.backend.base import ProbeResult
from scooterflasher.backend.errors import BackendConnectionError
from scooterflasher.backend.fake import FakeBackend
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.probe_tab import ProbeTab, _default_backend_factory
from scooterflasher.registry.loader import DeviceRegistry
from scooterflasher.userdata import esc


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


def test_probe_success_logs_userdata_when_available(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")
    target = state.target
    profile = state.profile
    rule = profile.serial_number_rule
    assert rule is not None and rule.target_id == target.id

    blob = esc.serialize(
        esc.create_blank(),
        sn_offset=rule.offset,
        sn_length=rule.length,
        serial="N4GSD0000C0001",
        mileage_km=12.5,
        activated=True,
    )
    fake = FakeBackend(chip_id="fake-chip")
    fake.write_memory(target, target.region(rule.region), blob)
    tab = ProbeTab(state, backend_factory=lambda _state: fake)
    qtbot.addWidget(tab)

    tab.probe_button.click()
    qtbot.waitUntil(lambda: tab.probe_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "serial number:    N4GSD0000C0001" in text
    assert "total mileage:    12.5 km" in text
    assert "activated:        True" in text


def test_probe_logs_unavailable_userdata_when_blob_has_no_magic(qtbot) -> None:
    state = AppState()
    _select_device(state, "ninebot-g2")

    # Default FakeBackend buffer is 0xFF-filled - no magic bytes present.
    fake = FakeBackend(chip_id="fake-chip")
    tab = ProbeTab(state, backend_factory=lambda _state: fake)
    qtbot.addWidget(tab)

    tab.probe_button.click()
    qtbot.waitUntil(lambda: tab.probe_button.isEnabled(), timeout=2000)

    text = tab.log.toPlainText()
    assert "userdata:         unavailable" in text
    assert "serial number:" not in text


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


def test_default_backend_factory_respects_allow_clone_chip(qapp) -> None:
    state = AppState()
    assert _default_backend_factory(state).allow_clone_chip is False

    state.set_allow_clone_chip(True)
    assert _default_backend_factory(state).allow_clone_chip is True
