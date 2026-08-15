"""``scooterflasher verify`` — verify current memory against selected artifacts."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.command()
def verify() -> None:
    """Verify current target memory against selected artifacts without erasing."""
    raise NotYetImplemented("verify")
