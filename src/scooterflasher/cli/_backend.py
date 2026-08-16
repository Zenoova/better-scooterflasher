"""Build an OpenOCDBackend from CLI flags + configured defaults."""

from __future__ import annotations

from pathlib import Path

from scooterflasher.backend.openocd.adapters import AdapterConfig
from scooterflasher.backend.openocd.backend import OpenOCDBackend
from scooterflasher.config.settings import Settings
from scooterflasher.domain.enums import AdapterKind


def resolve_adapter_config(
    *,
    settings: Settings,
    adapter_kind: str | None,
    adapter_serial: str | None,
    clock_khz: int | None,
    gpio_chip: int | None,
    gpio_swdio: int | None,
    gpio_swclk: int | None,
    gpio_reset: int | None,
    custom_interface_cfg: Path | None,
) -> AdapterConfig:
    kind = AdapterKind(adapter_kind) if adapter_kind is not None else settings.default_adapter
    return AdapterConfig(
        kind=kind,
        serial=adapter_serial,
        clock_khz=clock_khz if clock_khz is not None else settings.default_clock_khz,
        gpio_chip=gpio_chip if gpio_chip is not None else settings.default_gpio_chip,
        gpio_swdio=gpio_swdio if gpio_swdio is not None else settings.default_gpio_swdio,
        gpio_swclk=gpio_swclk if gpio_swclk is not None else settings.default_gpio_swclk,
        gpio_reset=gpio_reset,
        custom_interface_cfg=custom_interface_cfg,
    )


def build_backend(
    adapter_config: AdapterConfig, *, openocd_path: str, timeout: float
) -> OpenOCDBackend:
    return OpenOCDBackend(adapter_config=adapter_config, openocd_path=openocd_path, timeout=timeout)
