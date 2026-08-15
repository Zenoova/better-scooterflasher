"""``scooterflasher backup`` — create and validate recovery artifacts."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.command()
def backup() -> None:
    """Create and validate a timestamped, hashed recovery backup."""
    raise NotYetImplemented("backup")
