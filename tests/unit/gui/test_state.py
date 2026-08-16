from __future__ import annotations

from scooterflasher.domain.enums import AdapterKind
from scooterflasher.gui.state import AppState


def test_initial_state_has_no_profile_or_target(qapp) -> None:
    state = AppState()
    assert state.profile is None
    assert state.target is None
    assert state.adapter_config.kind == AdapterKind.AUTO
    assert state.allow_clone_chip is False


def test_set_profile_single_target_auto_selects_it(qapp, qtbot) -> None:
    state = AppState()
    profile_events = []
    target_events = []
    state.profile_changed.connect(profile_events.append)
    state.target_changed.connect(target_events.append)

    profile = state.registry.get("ninebot-g2")  # single -esc target
    state.set_profile(profile)

    assert state.profile is profile
    assert state.target is profile.targets[0]
    assert profile_events == [profile]
    assert target_events == [profile.targets[0]]


def test_set_profile_multi_target_leaves_target_unset(qapp) -> None:
    state = AppState()
    profile = state.registry.get("xiaomi-pro-2")  # esc + ble
    state.set_profile(profile)
    assert state.target is None


def test_set_target_explicitly(qapp) -> None:
    state = AppState()
    profile = state.registry.get("xiaomi-pro-2")
    state.set_profile(profile)
    ble_target = next(t for t in profile.targets if t.id.endswith("-ble"))

    events = []
    state.target_changed.connect(events.append)
    state.set_target(ble_target)

    assert state.target is ble_target
    assert events == [ble_target]


def test_set_adapter_config_emits_signal(qapp) -> None:
    from scooterflasher.backend.openocd.adapters import AdapterConfig

    state = AppState()
    events = []
    state.adapter_config_changed.connect(events.append)

    config = AdapterConfig(kind=AdapterKind.STLINK)
    state.set_adapter_config(config)

    assert state.adapter_config is config
    assert events == [config]


def test_set_allow_clone_chip_emits_signal(qapp) -> None:
    state = AppState()
    events = []
    state.allow_clone_chip_changed.connect(events.append)

    state.set_allow_clone_chip(True)

    assert state.allow_clone_chip is True
    assert events == [True]
