from __future__ import annotations

from pathlib import Path, PureWindowsPath

import pytest

from scooterflasher.backend.errors import UnsupportedCombinationError
from scooterflasher.backend.openocd.adapters import AdapterConfig, interface_commands
from scooterflasher.domain.enums import AdapterKind


def test_auto_kind_is_rejected() -> None:
    with pytest.raises(UnsupportedCombinationError):
        interface_commands(AdapterConfig(kind=AdapterKind.AUTO))


def test_raspberry_pi_gpio_default_pins_match_the_ported_fork_commit() -> None:
    argv = interface_commands(AdapterConfig(kind=AdapterKind.RASPBERRY_PI_GPIO))
    joined = " ".join(argv)
    assert "adapter driver linuxgpiod" in joined
    assert "swclk 23 -chip 0" in joined
    assert "swdio 22 -chip 0" in joined
    assert "reset_config none" in joined  # no SRST wired by default


def test_raspberry_pi_gpio_custom_pins() -> None:
    argv = interface_commands(
        AdapterConfig(kind=AdapterKind.RASPBERRY_PI_GPIO, gpio_chip=1, gpio_swdio=5, gpio_swclk=6)
    )
    joined = " ".join(argv)
    assert "swclk 6 -chip 1" in joined
    assert "swdio 5 -chip 1" in joined


def test_raspberry_pi_gpio_with_reset_pin_configured() -> None:
    argv = interface_commands(AdapterConfig(kind=AdapterKind.RASPBERRY_PI_GPIO, gpio_reset=27))
    joined = " ".join(argv)
    assert "srst 27 -chip 0" in joined
    assert "reset_config none" not in joined


def test_stlink_uses_stock_interface_file() -> None:
    argv = interface_commands(AdapterConfig(kind=AdapterKind.STLINK))
    assert argv == ["-f", "interface/stlink.cfg"]


def test_cmsis_dap_and_jlink_use_stock_files() -> None:
    assert (
        interface_commands(AdapterConfig(kind=AdapterKind.CMSIS_DAP))[1]
        == "interface/cmsis-dap.cfg"
    )
    assert interface_commands(AdapterConfig(kind=AdapterKind.JLINK))[1] == "interface/jlink.cfg"


def test_serial_and_clock_are_appended() -> None:
    argv = interface_commands(
        AdapterConfig(kind=AdapterKind.STLINK, serial="1234ABCD", clock_khz=4000)
    )
    joined = " ".join(argv)
    assert "adapter serial 1234ABCD" in joined
    assert "adapter speed 4000" in joined


def test_custom_kind_requires_cfg_path() -> None:
    with pytest.raises(ValueError, match="custom_interface_cfg"):
        AdapterConfig(kind=AdapterKind.CUSTOM)


def test_custom_kind_uses_provided_path() -> None:
    argv = interface_commands(
        AdapterConfig(kind=AdapterKind.CUSTOM, custom_interface_cfg=Path("/tmp/my.cfg"))
    )
    assert argv == ["-f", "/tmp/my.cfg"]


def test_custom_kind_passes_windows_paths_with_forward_slashes() -> None:
    # OpenOCD parses paths as Tcl, where a backslash is an escape character.
    argv = interface_commands(
        AdapterConfig(
            kind=AdapterKind.CUSTOM,
            custom_interface_cfg=PureWindowsPath(r"C:\openocd\my.cfg"),
        )
    )
    assert argv == ["-f", "C:/openocd/my.cfg"]


def test_non_positive_clock_is_rejected() -> None:
    with pytest.raises(ValueError, match="clock_khz"):
        AdapterConfig(kind=AdapterKind.STLINK, clock_khz=0)
