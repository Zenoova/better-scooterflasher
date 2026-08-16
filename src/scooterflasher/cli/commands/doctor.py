"""``scooterflasher doctor`` — inspect the local install and environment."""

from __future__ import annotations

import click

from scooterflasher.cli._output import emit
from scooterflasher.diagnostics import run_checks


@click.command()
@click.pass_context
def doctor(ctx: click.Context) -> None:
    """Inspect the Python/application/OpenOCD install, adapters, and config state."""
    checks = run_checks()
    all_ok = all(c.ok for c in checks)

    data = {"ok": all_ok, "checks": [c.__dict__ for c in checks]}
    lines = [f"{'OK  ' if c.ok else 'FAIL'}  {c.name}: {c.detail}" for c in checks]
    text = "\n".join(lines)
    emit(ctx, data, text)

    if not all_ok:
        ctx.exit(1)
