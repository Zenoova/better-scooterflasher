"""Shared helpers for rendering command output as text or JSON."""

from __future__ import annotations

import json
from typing import Any

import click


def emit(ctx: click.Context, data: dict[str, Any], text: str) -> None:
    """Print ``text`` for humans, or ``data`` as JSON when ``--json`` was passed."""
    if ctx.obj and ctx.obj.get("json"):
        click.echo(json.dumps(data, indent=2, sort_keys=True))
    else:
        click.echo(text)


class NotYetImplemented(click.ClickException):
    """Raised by CLI commands whose backing subsystem has not landed yet.

    ScooterFlasher V2 is built as a sequence of small, tested commits. This
    marks a command surface that is intentionally scaffolded ahead of its
    implementation, per the documented build sequence, rather than a silent
    no-op or a fake success.
    """

    exit_code = 1

    def __init__(self, feature: str) -> None:
        super().__init__(f"'{feature}' is not implemented yet in this V2 build stage.")
