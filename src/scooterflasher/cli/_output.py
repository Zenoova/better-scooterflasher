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
