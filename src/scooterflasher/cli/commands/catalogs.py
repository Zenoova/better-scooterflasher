"""``scooterflasher catalogs list/update/validate`` — manage firmware catalog sources."""

from __future__ import annotations

import click

from scooterflasher.cli._output import NotYetImplemented


@click.group()
def catalogs() -> None:
    """Manage explicit firmware/device catalog sources."""


@catalogs.command("list")
def catalogs_list() -> None:
    """List configured catalog sources and their precedence."""
    raise NotYetImplemented("catalogs list")


@catalogs.command("update")
def catalogs_update() -> None:
    """Download and verify catalog updates (explicit user action only)."""
    raise NotYetImplemented("catalogs update")


@catalogs.command("validate")
def catalogs_validate() -> None:
    """Validate all configured catalog sources without downloading."""
    raise NotYetImplemented("catalogs validate")
