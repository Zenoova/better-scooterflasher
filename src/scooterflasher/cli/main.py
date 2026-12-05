"""Entry point and top-level command group for the ``scooterflasher`` CLI."""

from __future__ import annotations

import click

from scooterflasher import __version__


@click.group()
@click.version_option(version=__version__, prog_name="scooterflasher")
@click.option("--json", "json_output", is_flag=True, help="Emit machine-readable JSON output.")
@click.pass_context
def cli(ctx: click.Context, json_output: bool) -> None:
    """Better ScooterFlasher — safety-first firmware recovery and flashing tool."""
    ctx.ensure_object(dict)
    ctx.obj["json"] = json_output


def _register_commands() -> None:
    from scooterflasher.cli.commands import (
        adapters,
        backup,
        catalogs,
        devices,
        doctor,
        flash,
        plan,
        probe,
        restore,
        verify,
    )

    cli.add_command(doctor.doctor)
    cli.add_command(devices.devices)
    cli.add_command(adapters.adapters)
    cli.add_command(probe.probe)
    cli.add_command(backup.backup)
    cli.add_command(plan.plan)
    cli.add_command(flash.flash)
    cli.add_command(verify.verify)
    cli.add_command(restore.restore)
    cli.add_command(catalogs.catalogs)


_register_commands()


def main() -> None:
    cli()
