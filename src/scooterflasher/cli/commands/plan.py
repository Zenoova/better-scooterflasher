"""``scooterflasher plan`` — produce a dry-run flash plan without destructive commands."""

from __future__ import annotations

import click

from scooterflasher.cli._catalog import build_catalog_service
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.cli._resolve import resolve_or_pick_profile, resolve_or_pick_target
from scooterflasher.cli._wizard import is_interactive, pick_flash_options
from scooterflasher.cli._writes import resolve_writes
from scooterflasher.config.settings import load_settings
from scooterflasher.flashops.plan import FlashOptions, PlanError, build_plan
from scooterflasher.registry.loader import DeviceRegistry


@click.command()
@click.option(
    "--device",
    default=None,
    help="Model id or alias. If omitted interactively, an interactive picker is shown.",
)
@click.option("--target", "target_id", default=None, help="Target id within the profile.")
@click.option(
    "--write",
    "write_specs",
    multiple=True,
    help="REGION=PATH: write a raw local file to a region (unverified provenance).",
)
@click.option(
    "--artifact",
    "artifact_specs",
    multiple=True,
    help="REGION=ARTIFACT_ID: write a cached catalog artifact to a region.",
)
@click.option(
    "--mass-erase", is_flag=True, help="Erase the whole target, not just written regions."
)
@click.option("--skip-backup", is_flag=True, help="Do not back up readable memory first.")
@click.option("--serial-number", default=None, help="New serial number to write.")
@click.option(
    "--activation",
    type=click.Choice(["true", "false"]),
    default=None,
    help="Change the activation state.",
)
@click.option("--mileage-km", type=float, default=None, help="New odometer value, in km.")
@click.option(
    "--force-hardware-mismatch",
    is_flag=True,
    help="Proceed even if the detected chip doesn't match the profile.",
)
@click.pass_context
def plan(
    ctx: click.Context,
    device: str | None,
    target_id: str | None,
    write_specs: tuple[str, ...],
    artifact_specs: tuple[str, ...],
    mass_erase: bool,
    skip_backup: bool,
    serial_number: str | None,
    activation: str | None,
    mileage_km: float | None,
    force_hardware_mismatch: bool,
) -> None:
    """Produce a human- and machine-readable flash plan without touching the target."""
    registry = DeviceRegistry.load_builtin()
    profile = resolve_or_pick_profile(registry, device)
    target = resolve_or_pick_target(profile, target_id)
    settings = load_settings()
    catalog_service = build_catalog_service(settings)

    nothing_specified = (
        not write_specs
        and not artifact_specs
        and not mass_erase
        and not skip_backup
        and serial_number is None
        and activation is None
        and mileage_km is None
    )
    if nothing_specified and is_interactive():
        options = pick_flash_options(catalog_service, target)
    else:
        writes = resolve_writes(write_specs, artifact_specs, catalog_service)
        options = FlashOptions(
            writes=writes,
            mass_erase=mass_erase,
            skip_backup=skip_backup,
            force_hardware_mismatch=force_hardware_mismatch,
            serial_number=serial_number,
            activation=(activation == "true") if activation is not None else None,
            mileage_km=mileage_km,
        )

    try:
        flash_plan = build_plan(profile, target, options)
    except PlanError as exc:
        raise wrap_exception(exc) from exc

    lines = [f"model: {flash_plan.model_id}  target: {flash_plan.target_id}"]
    lines.append(f"backup required: {flash_plan.backup_required}")
    if flash_plan.confirmations_required:
        lines.append("confirmations required: " + ", ".join(flash_plan.confirmations_required))
    if flash_plan.warnings:
        lines.append("warnings:")
        lines += [f"  - {w}" for w in flash_plan.warnings]
    lines.append("items:")
    for item in flash_plan.items:
        size = f" ({item.size_bytes} bytes)" if item.size_bytes is not None else ""
        artifact = f" [{item.artifact_id}]" if item.artifact_id else ""
        lines.append(f"  - {item.action:<8} {item.region_name}{size}{artifact}")

    emit(ctx, flash_plan.as_dict(), "\n".join(lines))
