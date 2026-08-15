"""``scooterflasher flash`` — execute an approved flash plan safely."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.command()
def flash() -> None:
    """Execute an approved flash plan through the safe flash state machine."""
    raise NotYetImplemented("flash")
