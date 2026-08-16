from __future__ import annotations

import click
import pytest

from scooterflasher.cli._resolve import resolve_profile, resolve_target
from scooterflasher.registry.loader import DeviceRegistry


def test_resolve_profile_by_model_id() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = resolve_profile(registry, "xiaomi-m365")
    assert profile.model_id == "xiaomi-m365"


def test_resolve_profile_unknown_raises_click_exception() -> None:
    registry = DeviceRegistry.load_builtin()
    with pytest.raises(click.ClickException, match="devices list"):
        resolve_profile(registry, "not-a-real-model")


def test_resolve_target_explicit() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("xiaomi-pro-2")  # has both esc and ble targets
    target = resolve_target(profile, "xiaomi-pro-2-ble")
    assert target.id == "xiaomi-pro-2-ble"


def test_resolve_target_unknown_id_raises() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("xiaomi-pro-2")
    with pytest.raises(click.ClickException, match="no target"):
        resolve_target(profile, "does-not-exist")


def test_resolve_target_ambiguous_without_explicit_id_raises() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("xiaomi-pro-2")  # 2 targets
    with pytest.raises(click.ClickException, match="multiple targets"):
        resolve_target(profile, None)


def test_resolve_target_single_target_profile_defaults_without_flag() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("ninebot-g2")  # ESC-only, single target
    target = resolve_target(profile, None)
    assert target.id == "ninebot-g2-esc"
