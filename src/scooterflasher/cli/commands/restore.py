"""``scooterflasher restore`` — restore a compatible backup with flash-grade safeguards."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.command()
def restore() -> None:
    """Restore a compatible backup with the same safeguards as flashing."""
    raise NotYetImplemented("restore")
