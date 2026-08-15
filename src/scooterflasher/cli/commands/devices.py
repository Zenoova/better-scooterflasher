"""``scooterflasher devices list/show/validate`` — inspect device profiles."""

from __future__ import annotations

import click

from scooterflasher.cli._output import emit
from scooterflasher.registry.loader import DeviceRegistry, RegistryError, UnknownModelError


@click.group()
def devices() -> None:
    """Inspect supported device profiles and their capability status."""


@devices.command("list")
@click.pass_context
def devices_list(ctx: click.Context) -> None:
    """List all known device profiles."""
    registry = DeviceRegistry.load_builtin()
    rows = [
        {
            "model_id": p.model_id,
            "display_name": p.display_name,
            "manufacturer": p.manufacturer,
            "support_status": p.support_status.value,
            "targets": [t.id for t in p.targets],
        }
        for p in sorted(registry, key=lambda p: p.model_id)
    ]
    text_lines = [
        f"{r['model_id']:<22} {r['support_status']:<13} {r['display_name']}" for r in rows
    ]
    emit(ctx, {"profiles": rows}, "\n".join(text_lines))


@devices.command("show")
@click.argument("model_id")
@click.pass_context
def devices_show(ctx: click.Context, model_id: str) -> None:
    """Show full detail for one device profile."""
    registry = DeviceRegistry.load_builtin()
    try:
        profile = registry.get(model_id)
    except UnknownModelError as exc:
        raise click.ClickException(str(exc)) from exc

    data = profile.model_dump(mode="json")
    lines = [
        f"model_id:       {profile.model_id}",
        f"display_name:   {profile.display_name}",
        f"manufacturer:   {profile.manufacturer}",
        f"aliases:        {', '.join(profile.aliases) or '(none)'}",
        f"support_status: {profile.support_status.value}",
        "targets:",
    ]
    for target in profile.targets:
        lines.append(f"  - {target.id} ({target.mcu.name}, {target.protocol})")
        for region in target.regions:
            lines.append(
                f"      {region.name:<12} {region.kind.value:<10} "
                f"start={region.start:#010x} length={region.length}"
            )
    if profile.serial_number_rule:
        rule = profile.serial_number_rule
        lines.append(
            f"serial_number:  target={rule.target_id} region={rule.region} "
            f"offset={rule.offset} length={rule.length}"
        )
    lines.append(f"notes:          {profile.notes or '(none)'}")

    emit(ctx, data, "\n".join(lines))


@devices.command("validate")
@click.pass_context
def devices_validate(ctx: click.Context) -> None:
    """Validate every device profile against the registry schema."""
    try:
        registry = DeviceRegistry.load_builtin()
    except RegistryError as exc:
        emit(ctx, {"ok": False, "error": str(exc)}, f"FAIL  {exc}")
        ctx.exit(1)
        return

    text = f"OK    {len(registry)} device profiles validated successfully"
    emit(ctx, {"ok": True, "count": len(registry)}, text)
