"""Tests for the "resolve from flags, else fall back to an interactive
picker, else fail clearly" logic in _resolve.py and _backend.py."""

from __future__ import annotations

from unittest.mock import patch

import click
import pytest

from scooterflasher.cli import _wizard
from scooterflasher.cli._backend import resolve_or_pick_adapter_config
from scooterflasher.cli._resolve import resolve_or_pick_profile, resolve_or_pick_target
from scooterflasher.config.settings import Settings
from scooterflasher.domain.enums import AdapterKind
from scooterflasher.registry.loader import DeviceRegistry


@pytest.fixture
def registry() -> DeviceRegistry:
    return DeviceRegistry.load_builtin()


def test_explicit_device_never_touches_the_wizard(registry: DeviceRegistry) -> None:
    with patch.object(_wizard, "pick_device") as pick:
        profile = resolve_or_pick_profile(registry, "xiaomi-m365")
    pick.assert_not_called()
    assert profile.model_id == "xiaomi-m365"


def test_missing_device_non_interactive_fails_clearly(
    registry: DeviceRegistry, monkeypatch
) -> None:
    monkeypatch.setattr(_wizard, "is_interactive", lambda: False)
    with pytest.raises(click.ClickException, match="--device"):
        resolve_or_pick_profile(registry, None)


def test_missing_device_interactive_launches_picker(registry: DeviceRegistry, monkeypatch) -> None:
    monkeypatch.setattr(_wizard, "is_interactive", lambda: True)
    with patch.object(_wizard, "pick_device", return_value=registry.get("ninebot-g2")) as pick:
        profile = resolve_or_pick_profile(registry, None)
    pick.assert_called_once_with(registry)
    assert profile.model_id == "ninebot-g2"


def test_explicit_target_never_touches_the_wizard(registry: DeviceRegistry) -> None:
    profile = registry.get("xiaomi-pro-2")
    with patch.object(_wizard, "pick_target") as pick:
        target = resolve_or_pick_target(profile, "xiaomi-pro-2-ble")
    pick.assert_not_called()
    assert target.id == "xiaomi-pro-2-ble"


def test_single_target_profile_never_touches_the_wizard(registry: DeviceRegistry) -> None:
    profile = registry.get("ninebot-g2")
    with patch.object(_wizard, "pick_target") as pick:
        target = resolve_or_pick_target(profile, None)
    pick.assert_not_called()
    assert target.id == "ninebot-g2-esc"


def test_ambiguous_target_non_interactive_fails_clearly(
    registry: DeviceRegistry, monkeypatch
) -> None:
    monkeypatch.setattr(_wizard, "is_interactive", lambda: False)
    profile = registry.get("xiaomi-pro-2")
    with pytest.raises(click.ClickException, match="multiple targets"):
        resolve_or_pick_target(profile, None)


def test_ambiguous_target_interactive_launches_picker(
    registry: DeviceRegistry, monkeypatch
) -> None:
    monkeypatch.setattr(_wizard, "is_interactive", lambda: True)
    profile = registry.get("xiaomi-pro-2")
    with patch.object(_wizard, "pick_target", return_value=profile.targets[1]) as pick:
        target = resolve_or_pick_target(profile, None)
    pick.assert_called_once_with(profile)
    assert target.id == profile.targets[1].id


def test_explicit_adapter_flag_never_touches_the_wizard() -> None:
    with patch.object(_wizard, "pick_adapter_config") as pick:
        config = resolve_or_pick_adapter_config(
            settings=Settings(),
            adapter_kind="stlink",
            adapter_serial=None,
            clock_khz=None,
            gpio_chip=None,
            gpio_swdio=None,
            gpio_swclk=None,
            gpio_reset=None,
            custom_interface_cfg=None,
        )
    pick.assert_not_called()
    assert config.kind == AdapterKind.STLINK


def test_configured_default_adapter_never_touches_the_wizard() -> None:
    settings = Settings(default_adapter=AdapterKind.RASPBERRY_PI_GPIO)
    with patch.object(_wizard, "pick_adapter_config") as pick:
        config = resolve_or_pick_adapter_config(
            settings=settings,
            adapter_kind=None,
            adapter_serial=None,
            clock_khz=None,
            gpio_chip=None,
            gpio_swdio=None,
            gpio_swclk=None,
            gpio_reset=None,
            custom_interface_cfg=None,
        )
    pick.assert_not_called()
    assert config.kind == AdapterKind.RASPBERRY_PI_GPIO


def test_no_adapter_info_non_interactive_falls_back_to_auto(monkeypatch) -> None:
    monkeypatch.setattr(_wizard, "is_interactive", lambda: False)
    config = resolve_or_pick_adapter_config(
        settings=Settings(),
        adapter_kind=None,
        adapter_serial=None,
        clock_khz=None,
        gpio_chip=None,
        gpio_swdio=None,
        gpio_swclk=None,
        gpio_reset=None,
        custom_interface_cfg=None,
    )
    assert config.kind == AdapterKind.AUTO


def test_no_adapter_info_interactive_launches_picker(monkeypatch) -> None:
    monkeypatch.setattr(_wizard, "is_interactive", lambda: True)
    from scooterflasher.backend.openocd.adapters import AdapterConfig

    expected = AdapterConfig(kind=AdapterKind.STLINK)
    with patch.object(_wizard, "pick_adapter_config", return_value=expected) as pick:
        config = resolve_or_pick_adapter_config(
            settings=Settings(),
            adapter_kind=None,
            adapter_serial=None,
            clock_khz=None,
            gpio_chip=None,
            gpio_swdio=None,
            gpio_swclk=None,
            gpio_reset=None,
            custom_interface_cfg=None,
        )
    pick.assert_called_once()
    assert config is expected
