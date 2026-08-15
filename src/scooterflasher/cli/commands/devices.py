"""``scooterflasher devices list/show/validate`` — inspect device profiles."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.group()
def devices() -> None:
    """Inspect supported device profiles and their capability status."""


@devices.command("list")
def devices_list() -> None:
    """List all known device profiles."""
    raise NotYetImplemented("devices list")


@devices.command("show")
@click.argument("model_id")
def devices_show(model_id: str) -> None:
    """Show full detail for one device profile."""
    raise NotYetImplemented("devices show")


@devices.command("validate")
def devices_validate() -> None:
    """Validate every device profile against the registry schema."""
    raise NotYetImplemented("devices validate")
