"""``scooterflasher verify`` — verify current memory against selected artifacts."""

from __future__ import annotations

from pathlib import Path

import click

from scooterflasher.backend.errors import BackendError
from scooterflasher.cli._backend import build_backend, resolve_or_pick_adapter_config
from scooterflasher.cli._catalog import build_catalog_service
from scooterflasher.cli._common import hardware_options
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.cli._resolve import resolve_or_pick_profile, resolve_or_pick_target
from scooterflasher.cli._wizard import is_interactive, pick_firmware_writes
from scooterflasher.cli._writes import resolve_writes
from scooterflasher.config.settings import load_settings
from scooterflasher.exit_codes import ExitCode
from scooterflasher.registry.loader import DeviceRegistry


@click.command()
@hardware_options
@click.option("--write", "write_specs", multiple=True, help="REGION=PATH to verify against.")
@click.option(
    "--artifact",
    "artifact_specs",
    multiple=True,
    help="REGION=KIND:VERSION (kind: drv|ble|bms) to verify against.",
)
@click.pass_context
def verify(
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
) -> None:
    """Verify current target memory against selected artifacts without erasing."""
    registry = DeviceRegistry.load_builtin()
    profile = resolve_or_pick_profile(registry, device)
    target = resolve_or_pick_target(profile, target_id)
    settings = load_settings()
    catalog_service = build_catalog_service()

    if not write_specs and not artifact_specs:
        if not is_interactive():
            raise click.ClickException("pass at least one --write or --artifact to verify against")
        writes = pick_firmware_writes(catalog_service, profile.model_id, target)
        if not writes:
            raise click.ClickException("no regions selected to verify")
    else:
        writes = resolve_writes(write_specs, artifact_specs, profile.model_id, catalog_service)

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

    results: dict[str, bool] = {}
    try:
        backend.identify(target)
        for write in writes:
            region = target.region(write.region_name)
            results[write.region_name] = backend.verify_memory(target, region, write.data)
    except BackendError as exc:
        raise wrap_exception(exc) from exc
    finally:
        backend.disconnect()

    all_ok = all(results.values())
    lines = [f"{'OK  ' if ok else 'FAIL'}  {region}" for region, ok in results.items()]
    emit(ctx, {"ok": all_ok, "results": results}, "\n".join(lines))

    if not all_ok:
        ctx.exit(int(ExitCode.VERIFICATION_ERROR))
