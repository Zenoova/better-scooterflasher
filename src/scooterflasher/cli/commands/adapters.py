"""``scooterflasher adapters list`` — list available programming interfaces."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.group()
def adapters() -> None:
    """List available and configured programming interfaces."""


@adapters.command("list")
def adapters_list() -> None:
    """List available and configured OpenOCD adapter interfaces."""
    raise NotYetImplemented("adapters list")
