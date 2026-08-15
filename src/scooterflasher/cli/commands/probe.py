"""``scooterflasher probe`` — connect read-only and report what is detectable."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.command()
def probe() -> None:
    """Connect read-only and display what is actually detectable on the target."""
    raise NotYetImplemented("probe")
