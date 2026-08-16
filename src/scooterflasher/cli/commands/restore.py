"""``scooterflasher restore`` — restore a compatible backup with flash-grade safeguards."""

from __future__ import annotations

from pathlib import Path

import click

from scooterflasher.cli._backend import build_backend, resolve_or_pick_adapter_config
from scooterflasher.cli._common import hardware_options
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.cli._resolve import resolve_or_pick_profile, resolve_or_pick_target
from scooterflasher.cli._wizard import is_interactive, pick_backup_dir, pick_confirmations
from scooterflasher.config import paths
from scooterflasher.config.settings import load_settings
from scooterflasher.flashops.plan import build_plan
from scooterflasher.flashops.report import OperationReport
from scooterflasher.flashops.restore import build_restore_options
from scooterflasher.flashops.state_machine import FlashOperation, FlashOperationFailed
from scooterflasher.registry.loader import DeviceRegistry


@click.command()
@hardware_options
@click.option(
    "--backup-dir",
    type=click.Path(path_type=Path, exists=True, file_okay=False),
    default=None,
    help=(
        "A backup directory produced by 'scooterflasher backup'. If omitted in an "
        "interactive terminal, an interactive picker is shown."
    ),
)
@click.option(
    "--region", "regions", multiple=True, help="Restore only these regions (default: all)."
)
@click.option(
    "--confirm",
    "confirmations",
    multiple=True,
    help="Acknowledge one required confirmation token (see 'plan' output).",
)
@click.pass_context
def restore(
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
    backup_dir: Path | None,
    regions: tuple[str, ...],
    confirmations: tuple[str, ...],
) -> None:
    """Restore a compatible backup with the same safeguards as flashing."""
    registry = DeviceRegistry.load_builtin()
    profile = resolve_or_pick_profile(registry, device)
    target = resolve_or_pick_target(profile, target_id)
    settings = load_settings()

    if backup_dir is None:
        if not is_interactive():
            raise click.ClickException(
                "--backup-dir is required (pass it explicitly; no interactive terminal detected)"
            )
        backup_dir = pick_backup_dir(paths.backup_dir())

    try:
        options = build_restore_options(
            backup_dir, target, only_regions=frozenset(regions) if regions else None
        )
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    restore_plan = build_plan(profile, target, options)

    if not confirmations and restore_plan.confirmations_required and is_interactive():
        confirmations = tuple(pick_confirmations(list(restore_plan.confirmations_required)))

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
        restore_plan,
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
    return "\n".join(lines)
