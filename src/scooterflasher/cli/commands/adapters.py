"""``scooterflasher adapters list`` — list available programming interfaces."""

from __future__ import annotations

import shutil

import click

from scooterflasher.cli._output import emit
from scooterflasher.domain.enums import AdapterKind, SupportStatus

# Kept here (not per-profile) since this describes the adapter/interface
# layer itself, independent of any one device profile.
_ADAPTER_NOTES: dict[AdapterKind, tuple[SupportStatus, str]] = {
    AdapterKind.AUTO: (
        SupportStatus.UNSUPPORTED,
        "Must be resolved to a concrete adapter via --adapter before connecting.",
    ),
    AdapterKind.STLINK: (
        SupportStatus.EXPERIMENTAL,
        "Original ScooterFlasher V1 default adapter; implemented, not yet hardware-verified by V2.",
    ),
    AdapterKind.CMSIS_DAP: (
        SupportStatus.EXPERIMENTAL,
        "Uses OpenOCD's stock interface/cmsis-dap.cfg; not hardware-verified by V2.",
    ),
    AdapterKind.JLINK: (
        SupportStatus.EXPERIMENTAL,
        "Uses OpenOCD's stock interface/jlink.cfg; not hardware-verified by V2.",
    ),
    AdapterKind.RASPBERRY_PI_GPIO: (
        SupportStatus.EXPERIMENTAL,
        "Ported from better-scooterflasher-fork commit 10e16e2 (linuxgpiod, "
        "chip 0, SWDIO=GPIO22, SWCLK=GPIO23, no SRST by default); not "
        "hardware-verified by V2.",
    ),
    AdapterKind.CUSTOM: (
        SupportStatus.EXPERIMENTAL,
        "User-supplied OpenOCD interface config via --custom-interface-cfg.",
    ),
}


@click.group()
def adapters() -> None:
    """List available and configured programming interfaces."""


@adapters.command("list")
@click.pass_context
def adapters_list(ctx: click.Context) -> None:
    """List available and configured OpenOCD adapter interfaces."""
    openocd_available = shutil.which("openocd") is not None
    rows = [
        {
            "kind": kind.value,
            "support_status": status.value,
            "notes": notes,
        }
        for kind, (status, notes) in _ADAPTER_NOTES.items()
    ]
    text_lines = [f"openocd on PATH: {'yes' if openocd_available else 'no'}", ""]
    text_lines += [f"{r['kind']:<18} {r['support_status']:<13} {r['notes']}" for r in rows]
    emit(
        ctx,
        {"openocd_available": openocd_available, "adapters": rows},
        "\n".join(text_lines),
    )
