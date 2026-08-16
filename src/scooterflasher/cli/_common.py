"""Shared CLI option groups."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import click

from scooterflasher.domain.enums import AdapterKind

_F = TypeVar("_F", bound=Callable[..., object])


def hardware_options(fn: _F) -> _F:
    """Options every command that talks to a target needs: which device/
    target to operate on and which adapter/interface to use."""
    fn = click.option(
        "--device",
        default=None,
        help=(
            "Model id or alias (see 'scooterflasher devices list'). "
            "If omitted in an interactive terminal, an interactive picker is shown; "
            "otherwise this is required."
        ),
    )(fn)
    fn = click.option(
        "--target",
        "target_id",
        default=None,
        help="Target id within the profile; required if it has more than one.",
    )(fn)
    fn = click.option(
        "--adapter",
        "adapter_kind",
        type=click.Choice([k.value for k in AdapterKind]),
        default=None,
        help="Programming adapter kind. Defaults to the configured default_adapter.",
    )(fn)
    fn = click.option("--adapter-serial", default=None, help="Adapter USB serial to select.")(fn)
    fn = click.option("--clock-khz", type=int, default=None, help="SWD/JTAG clock speed.")(fn)
    fn = click.option("--gpio-chip", type=int, default=None, help="Raspberry Pi GPIO chip number.")(
        fn
    )
    fn = click.option("--gpio-swdio", type=int, default=None, help="Raspberry Pi SWDIO GPIO pin.")(
        fn
    )
    fn = click.option("--gpio-swclk", type=int, default=None, help="Raspberry Pi SWCLK GPIO pin.")(
        fn
    )
    fn = click.option(
        "--gpio-reset",
        type=int,
        default=None,
        help="Raspberry Pi SRST GPIO pin (omit if unwired).",
    )(fn)
    fn = click.option(
        "--custom-interface-cfg",
        type=click.Path(path_type=Path, exists=True, dir_okay=False),
        default=None,
        help="Path to a user-supplied OpenOCD interface config (adapter=custom).",
    )(fn)
    fn = click.option(
        "--clone-chip",
        is_flag=True,
        help=(
            "The target's genuine STM32F1 has been replaced with a "
            "flash-driver-compatible clone (GD32/AT32/...) that answers "
            "CPU identification differently; wildcard that check instead "
            "of refusing to attach. Only affects STM32F1-family targets."
        ),
    )(fn)
    fn = click.option(
        "--openocd-path", default="openocd", show_default=True, help="openocd executable."
    )(fn)
    fn = click.option(
        "--timeout",
        type=float,
        default=60.0,
        show_default=True,
        help="Per-openocd-invocation timeout, in seconds.",
    )(fn)
    return fn
