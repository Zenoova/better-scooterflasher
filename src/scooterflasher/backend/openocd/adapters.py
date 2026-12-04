"""Selectable/adaptable OpenOCD interface configuration.

Raspberry Pi GPIO defaults (chip 0, SWDIO=GPIO22, SWCLK=GPIO23, no SRST
wired) are ported from better-scooterflasher-fork commit 10e16e2, which
replaced the original ST-Link-only design — but this module keeps ST-Link,
CMSIS-DAP, and J-Link as first-class, equally configurable options rather
than replacing one single-adapter design with another.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from scooterflasher.backend.errors import UnsupportedCombinationError
from scooterflasher.domain.enums import AdapterKind

_STOCK_INTERFACE_CFG = {
    AdapterKind.STLINK: "interface/stlink.cfg",
    AdapterKind.CMSIS_DAP: "interface/cmsis-dap.cfg",
    AdapterKind.JLINK: "interface/jlink.cfg",
}


@dataclass(frozen=True)
class AdapterConfig:
    kind: AdapterKind
    serial: str | None = None
    clock_khz: int | None = None
    gpio_chip: int = 0
    gpio_swdio: int = 22
    gpio_swclk: int = 23
    gpio_reset: int | None = None
    custom_interface_cfg: Path | None = None

    def __post_init__(self) -> None:
        if self.clock_khz is not None and self.clock_khz <= 0:
            raise ValueError("clock_khz must be > 0 when set")
        if self.kind == AdapterKind.CUSTOM and self.custom_interface_cfg is None:
            raise ValueError("kind=custom requires custom_interface_cfg")


def interface_commands(config: AdapterConfig) -> list[str]:
    """Build the ``-c``/``-f`` argv fragment selecting and configuring the
    adapter interface. Raises UnsupportedCombinationError for kind=auto,
    which must already have been resolved to a concrete adapter before an
    OpenOCD invocation is built."""

    if config.kind == AdapterKind.AUTO:
        raise UnsupportedCombinationError(
            "adapter kind 'auto' must be resolved to a concrete adapter "
            "(see 'scooterflasher adapters list') before connecting"
        )

    argv: list[str] = []

    if config.kind == AdapterKind.RASPBERRY_PI_GPIO:
        argv += ["-c", "adapter driver linuxgpiod"]
        argv += ["-c", f"adapter gpio swclk {config.gpio_swclk} -chip {config.gpio_chip}"]
        argv += ["-c", f"adapter gpio swdio {config.gpio_swdio} -chip {config.gpio_chip}"]
        if config.gpio_reset is not None:
            argv += ["-c", f"adapter gpio srst {config.gpio_reset} -chip {config.gpio_chip}"]
        else:
            argv += ["-c", "reset_config none"]
        argv += ["-c", "transport select swd"]
    elif config.kind == AdapterKind.CUSTOM:
        assert config.custom_interface_cfg is not None
        argv += ["-f", config.custom_interface_cfg.as_posix()]
    else:
        argv += ["-f", _STOCK_INTERFACE_CFG[config.kind]]

    if config.serial is not None:
        argv += ["-c", f"adapter serial {config.serial}"]
    if config.clock_khz is not None:
        argv += ["-c", f"adapter speed {config.clock_khz}"]

    return argv
