from __future__ import annotations

from scooterflasher.cli._backend import resolve_adapter_config
from scooterflasher.config.settings import Settings
from scooterflasher.domain.enums import AdapterKind


def test_defaults_come_from_settings_when_no_flags_given() -> None:
    settings = Settings(default_adapter=AdapterKind.RASPBERRY_PI_GPIO, default_gpio_chip=3)
    config = resolve_adapter_config(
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
    assert config.kind == AdapterKind.RASPBERRY_PI_GPIO
    assert config.gpio_chip == 3


def test_explicit_flags_override_settings() -> None:
    settings = Settings(default_adapter=AdapterKind.RASPBERRY_PI_GPIO, default_gpio_chip=3)
    config = resolve_adapter_config(
        settings=settings,
        adapter_kind="stlink",
        adapter_serial="ABC123",
        clock_khz=2000,
        gpio_chip=None,
        gpio_swdio=None,
        gpio_swclk=None,
        gpio_reset=None,
        custom_interface_cfg=None,
    )
    assert config.kind == AdapterKind.STLINK
    assert config.serial == "ABC123"
    assert config.clock_khz == 2000
