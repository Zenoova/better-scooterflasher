"""``scooterflasher backup`` — create and validate recovery artifacts."""

from __future__ import annotations

from pathlib import Path

import click

from scooterflasher.backend.errors import BackendError
from scooterflasher.cli._backend import build_backend, resolve_or_pick_adapter_config
from scooterflasher.cli._common import hardware_options
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.cli._resolve import resolve_or_pick_profile, resolve_or_pick_target
from scooterflasher.config import paths
from scooterflasher.config.settings import load_settings
from scooterflasher.flashops.backup import read_backup, write_backup
from scooterflasher.registry.loader import DeviceRegistry


@click.command()
@hardware_options
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path, file_okay=False),
    default=None,
    help="Where to write the backup (defaults to the platform backup directory).",
)
@click.pass_context
def backup(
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
    output_dir: Path | None,
) -> None:
    """Create and validate a timestamped, hashed recovery backup."""
    registry = DeviceRegistry.load_builtin()
    profile = resolve_or_pick_profile(registry, device)
    target = resolve_or_pick_target(profile, target_id)
    settings = load_settings()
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

    try:
        identify_result = backend.identify(target)
        if not identify_result.matches_expected:
            raise click.ClickException(
                f"detected chip does not match target {target.id!r}; refusing to back up "
                "without --force-hardware-mismatch support (not offered for backup: "
                "re-run 'scooterflasher probe' first to confirm what's connected)"
            )
        backend.halt(target)
        region_data = {r.name: backend.read_memory(target, r) for r in target.regions}
    except BackendError as exc:
        raise wrap_exception(exc) from exc
    finally:
        backend.disconnect()

    backup_root = output_dir if output_dir is not None else paths.backup_dir()
    backup_dir, manifest = write_backup(backup_root, profile.model_id, target.id, region_data)
    read_backup(backup_dir)  # validate: re-hash every region file before reporting success

    emit(
        ctx,
        {"backup_path": str(backup_dir), "regions": manifest.regions},
        f"backup written to {backup_dir}",
    )
