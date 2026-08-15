"""``scooterflasher plan`` — produce a dry-run flash plan without destructive commands."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.command()
def plan() -> None:
    """Produce a human- and machine-readable flash plan without touching the target."""
    raise NotYetImplemented("plan")
