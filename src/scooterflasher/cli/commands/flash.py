"""``scooterflasher flash`` — execute an approved flash plan safely."""

from __future__ import annotations

from pathlib import Path

import click

from scooterflasher.cli._backend import build_backend, resolve_or_pick_adapter_config
from scooterflasher.cli._catalog import build_catalog_service
from scooterflasher.cli._common import hardware_options
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.cli._resolve import resolve_or_pick_profile, resolve_or_pick_target
from scooterflasher.cli._wizard import is_interactive, pick_confirmations, pick_flash_options
from scooterflasher.cli._writes import resolve_writes
from scooterflasher.config import paths
from scooterflasher.config.settings import load_settings
from scooterflasher.flashops.plan import FlashOptions, PlanError, build_plan
from scooterflasher.flashops.report import OperationReport
from scooterflasher.flashops.state_machine import FlashOperation, FlashOperationFailed
from scooterflasher.registry.loader import DeviceRegistry


@click.command()
@hardware_options
@click.option("--write", "write_specs", multiple=True, help="REGION=PATH to write.")
@click.option(
    "--artifact",
    "artifact_specs",
    multiple=True,
    help="REGION=KIND:VERSION (kind: drv|ble|bms): download and write a cataloged firmware.",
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
    "--extract-uid",
    is_flag=True,
    help=(
        "Read the target's factory-programmed unique ID (STM32F1 only) and "
        "embed it in the userdata being written."
    ),
)
@click.option(
    "--force-hardware-mismatch",
    is_flag=True,
    help="Proceed even if the detected chip doesn't match the profile.",
)
@click.option(
    "--confirm",
    "confirmations",
    multiple=True,
    help="Acknowledge one required confirmation token (repeat for each; see 'plan' output).",
)
@click.pass_context
def flash(
    ctx: click.Context,
    device: str | None,
    target_id: str | None,
    adapter_kind: str | None,
    adapter_serial: str | None,
    clock_khz: int | None,
    gpio_chip: int | None,
    gpio_swdio: int | None,
    gpio_swclk: int | None,
    gpio_reset: int | None,
    custom_interface_cfg: Path | None,
    clone_chip: bool,
    openocd_path: str,
    timeout: float,
    write_specs: tuple[str, ...],
    artifact_specs: tuple[str, ...],
    mass_erase: bool,
    skip_backup: bool,
    serial_number: str | None,
    activation: str | None,
    mileage_km: float | None,
    extract_uid: bool,
    force_hardware_mismatch: bool,
    confirmations: tuple[str, ...],
) -> None:
    """Execute an approved flash plan through the safe flash state machine."""
    registry = DeviceRegistry.load_builtin()
    profile = resolve_or_pick_profile(registry, device)
    target = resolve_or_pick_target(profile, target_id)
    settings = load_settings()
    catalog_service = build_catalog_service()

    nothing_specified = not write_specs and not artifact_specs and not mass_erase
    if nothing_specified and is_interactive():
        options = pick_flash_options(catalog_service, profile.model_id, target)
    elif nothing_specified:
        raise click.ClickException("pass at least one --write/--artifact, or --mass-erase")
    else:
        writes = resolve_writes(write_specs, artifact_specs, profile.model_id, catalog_service)
        options = FlashOptions(
            writes=writes,
            mass_erase=mass_erase,
            skip_backup=skip_backup,
            force_hardware_mismatch=force_hardware_mismatch,
            serial_number=serial_number,
            activation=(activation == "true") if activation is not None else None,
            mileage_km=mileage_km,
            extract_uid=extract_uid,
        )

    try:
        flash_plan = build_plan(profile, target, options)
    except PlanError as exc:
        raise wrap_exception(exc) from exc

    if not confirmations and flash_plan.confirmations_required and is_interactive():
        confirmations = tuple(pick_confirmations(list(flash_plan.confirmations_required)))

    adapter_config = resolve_or_pick_adapter_config(
        settings=settings,
        adapter_kind=adapter_kind,
        adapter_serial=adapter_serial,
        clock_khz=clock_khz,
        gpio_chip=gpio_chip,
        gpio_swdio=gpio_swdio,
        gpio_swclk=gpio_swclk,
        gpio_reset=gpio_reset,
        custom_interface_cfg=custom_interface_cfg,
    )
    backend = build_backend(
        adapter_config, openocd_path=openocd_path, timeout=timeout, allow_clone_chip=clone_chip
    )

    operation = FlashOperation(
        backend,
        profile,
        target,
        flash_plan,
        options,
        backup_root=paths.backup_dir(),
        confirmed=frozenset(confirmations),
    )

    try:
        report = operation.run()
    except FlashOperationFailed as exc:
        emit(ctx, exc.report.as_dict(), _format_report(exc.report))
        raise wrap_exception(exc.cause) from exc.cause
    finally:
        backend.disconnect()

    emit(ctx, report.as_dict(), _format_report(report))


def _format_report(report: OperationReport) -> str:
    lines = [f"status: {report.status.value}"]
    for stage in report.stages:
        lines.append(f"  {stage.status.value:<10} {stage.stage.value}  {stage.message}")
    if report.backup_path:
        lines.append(f"backup: {report.backup_path}")
    if report.warnings:
        lines.append("warnings:")
        lines += [f"  - {w}" for w in report.warnings]
    return "\n".join(lines)
