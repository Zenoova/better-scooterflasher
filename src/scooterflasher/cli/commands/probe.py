"""``scooterflasher probe`` — connect read-only and report what is detectable."""

from __future__ import annotations

from pathlib import Path

import click

from scooterflasher.backend.errors import BackendError
from scooterflasher.cli._backend import build_backend, resolve_or_pick_adapter_config
from scooterflasher.cli._common import hardware_options
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.cli._resolve import resolve_or_pick_profile, resolve_or_pick_target
from scooterflasher.config.settings import load_settings
from scooterflasher.exit_codes import ExitCode
from scooterflasher.flashops.userdata_read import UserDataUnavailableError, read_esc_userdata
from scooterflasher.registry.loader import DeviceRegistry


@click.command()
@hardware_options
@click.pass_context
def probe(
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
) -> None:
    """Connect read-only and display what is actually detectable on the target."""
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

    rule = profile.serial_number_rule
    has_userdata_rule = rule is not None and rule.target_id == target.id

    userdata_result = None
    userdata_error: str | None = None
    try:
        probe_result = backend.probe()
        identify_result = backend.identify(target) if probe_result.connected else None
        if identify_result is not None and has_userdata_rule:
            try:
                userdata_result = read_esc_userdata(backend, profile, target)
            except UserDataUnavailableError as exc:
                userdata_error = str(exc)
    except BackendError as exc:
        raise wrap_exception(exc) from exc
    finally:
        backend.disconnect()

    data = {
        "model_id": profile.model_id,
        "target_id": target.id,
        "adapter": adapter_config.kind.value,
        "connected": probe_result.connected,
        "adapter_description": probe_result.adapter_description,
        "detected_chip_id": identify_result.detected_chip_id if identify_result else None,
        "matches_expected": identify_result.matches_expected if identify_result else None,
        "userdata": (
            {
                "serial": userdata_result.serial,
                "mileage_km": userdata_result.mileage_km,
                "activated": userdata_result.activated,
                "uid": userdata_result.uid.hex(),
            }
            if userdata_result is not None
            else None
        ),
    }
    lines = [
        f"model:            {profile.model_id}",
        f"target:           {target.id}",
        f"adapter:          {adapter_config.kind.value}",
        f"connected:        {probe_result.connected}",
        f"adapter info:     {probe_result.adapter_description}",
    ]
    if identify_result is not None:
        lines.append(f"detected chip id: {identify_result.detected_chip_id}")
        lines.append(f"matches expected: {identify_result.matches_expected}")
    if userdata_result is not None:
        lines.append(f"serial number:    {userdata_result.serial}")
        lines.append(f"total mileage:    {userdata_result.mileage_km} km")
        lines.append(f"activated:        {userdata_result.activated}")
        lines.append(f"uid:              {userdata_result.uid.hex()}")
    elif userdata_error is not None:
        lines.append(f"userdata:         unavailable ({userdata_error})")
    emit(ctx, data, "\n".join(lines))

    if not probe_result.connected:
        ctx.exit(int(ExitCode.CONNECTION_ERROR))
