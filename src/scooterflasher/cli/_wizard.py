"""Interactive, arrow-key/fuzzy-search prompts used when a required value
was not passed as a flag and stdin/stdout are a real terminal.

This module is purely additive: every command still works entirely from
flags in a non-interactive shell/CI (see ``is_interactive``), and nothing
here is ever invoked unless a value is genuinely missing. It never decides
*whether* a value is required — each command still enforces that itself —
only *how* to fill in a missing one when a human is actually there to ask.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import click
from InquirerPy import inquirer
from InquirerPy.base.control import Choice

from scooterflasher.backend.openocd.adapters import AdapterConfig
from scooterflasher.catalog.models import ModelFirmwareCatalog
from scooterflasher.catalog.service import CatalogService
from scooterflasher.catalog.sources import format_source_label
from scooterflasher.config.settings import Settings
from scooterflasher.domain.enums import AdapterKind, FirmwareKind, SupportStatus
from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.flashops.plan import FlashOptions, WriteRequest
from scooterflasher.registry.loader import DeviceRegistry

_SKIP = "__skip__"
_LOCAL_FILE = "__local_file__"

_CONFIRMATION_DESCRIPTIONS: dict[str, str] = {
    "mass_erase": "Erase the whole target, not just the regions being written.",
    "skip_backup": "Do NOT back up readable memory before writing.",
    "serial_number_change": "Change the serial number.",
    "activation_state_change": "Change the activation state.",
    "mileage_change": "Change the odometer value.",
    "uid_extraction": "Read the chip's factory unique ID and embed it in the userdata.",
    "forced_hardware_mismatch": "Proceed even though the detected chip doesn't match the profile.",
    "unlock_protected_target": "Unlock a protected target — this can erase its data.",
}


class WizardCancelled(Exception):
    """The user cancelled an interactive prompt (Ctrl-C/Ctrl-D)."""


def is_interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _execute(prompt: Any) -> Any:
    try:
        return prompt.execute()
    except KeyboardInterrupt as exc:
        raise WizardCancelled("interactive prompt cancelled") from exc


def _describe_confirmation(token: str) -> str:
    if token in _CONFIRMATION_DESCRIPTIONS:
        return _CONFIRMATION_DESCRIPTIONS[token]
    if token.startswith("experimental_profile:"):
        status = token.split(":", 1)[1]
        return f"This profile is marked {status!r} — not tested against real hardware."
    if token.startswith("unverified_artifact:"):
        artifact_id = token.split(":", 1)[1]
        return f"Firmware {artifact_id!r} has no verified provenance."
    return token


def pick_device(registry: DeviceRegistry) -> ScooterProfile:
    """Fuzzy-search over every registered profile's id/name/manufacturer."""
    choices = [
        Choice(
            value=p.model_id,
            name=(f"{p.model_id} — {p.display_name} ({p.manufacturer}) [{p.support_status.value}]"),
        )
        for p in sorted(registry, key=lambda p: p.model_id)
    ]
    model_id = _execute(
        inquirer.fuzzy(
            message="Search for a scooter model:",
            choices=choices,
            max_height="70%",
            border=True,
        )
    )
    return registry.get(str(model_id))


def pick_target(profile: ScooterProfile) -> Target:
    if len(profile.targets) == 1:
        return profile.targets[0]
    choices = [
        Choice(value=t.id, name=f"{t.id}  ({t.mcu.name}, {t.protocol})") for t in profile.targets
    ]
    target_id = _execute(
        inquirer.select(message=f"Target for {profile.model_id}:", choices=choices)
    )
    return next(t for t in profile.targets if t.id == target_id)


def pick_adapter_config(settings: Settings) -> AdapterConfig:
    choices = [Choice(value=k.value, name=k.value) for k in AdapterKind if k != AdapterKind.AUTO]
    kind = AdapterKind(_execute(inquirer.select(message="Programming adapter:", choices=choices)))

    serial: str | None = None
    gpio_chip = settings.default_gpio_chip
    gpio_swdio = settings.default_gpio_swdio
    gpio_swclk = settings.default_gpio_swclk
    gpio_reset: int | None = None
    custom_cfg: Path | None = None

    if kind == AdapterKind.RASPBERRY_PI_GPIO:
        gpio_chip = int(_execute(inquirer.number(message="GPIO chip:", default=gpio_chip)))
        gpio_swdio = int(_execute(inquirer.number(message="SWDIO GPIO pin:", default=gpio_swdio)))
        gpio_swclk = int(_execute(inquirer.number(message="SWCLK GPIO pin:", default=gpio_swclk)))
        if bool(_execute(inquirer.confirm(message="Is SRST wired?", default=False))):
            gpio_reset = int(_execute(inquirer.number(message="SRST GPIO pin:", default=0)))
    elif kind == AdapterKind.CUSTOM:
        custom_cfg = Path(str(_execute(inquirer.text(message="Path to OpenOCD interface config:"))))
    else:
        serial_input = str(
            _execute(inquirer.text(message="Adapter serial number (blank = auto):"))
        ).strip()
        serial = serial_input or None

    clock_input = str(
        _execute(inquirer.text(message="Clock speed in kHz (blank = default):"))
    ).strip()
    clock_khz = int(clock_input) if clock_input else settings.default_clock_khz

    return AdapterConfig(
        kind=kind,
        serial=serial,
        clock_khz=clock_khz,
        gpio_chip=gpio_chip,
        gpio_swdio=gpio_swdio,
        gpio_swclk=gpio_swclk,
        gpio_reset=gpio_reset,
        custom_interface_cfg=custom_cfg,
    )


def _infer_firmware_kind(target: Target) -> FirmwareKind | None:
    """Map a target's id suffix onto the catalog's board-kind vocabulary.

    Only -esc (drv) and -ble targets exist in the registry today; there is
    no bms target yet, so bms-cataloged firmware can't be resolved this
    way (see catalog/entries/README.md).
    """
    if target.id.endswith("-esc"):
        return FirmwareKind.DRV
    if target.id.endswith("-ble"):
        return FirmwareKind.BLE
    return None


def _pick_one_firmware(
    catalog_service: CatalogService,
    model_id: str,
    model_catalog: ModelFirmwareCatalog | None,
    kind: FirmwareKind | None,
    region_name: str,
) -> WriteRequest | None:
    candidates = (
        [v for v in model_catalog.versions if v.kind == kind]
        if model_catalog is not None and kind is not None
        else []
    )
    choices = [
        Choice(
            value=f"{v.kind.value}:{v.version}",
            name=(
                f"{v.kind.value} {v.version} " + ", ".join(format_source_label(u) for u in v.urls)
            ),
        )
        for v in candidates
    ]
    choices.append(Choice(value=_LOCAL_FILE, name="→ local file..."))
    choices.append(Choice(value=_SKIP, name="→ don't write this region"))

    picked = str(
        _execute(
            inquirer.fuzzy(
                message=f"Firmware for region {region_name!r}:",
                choices=choices,
                max_height="70%",
                border=True,
            )
        )
    )
    if picked == _SKIP:
        return None
    if picked == _LOCAL_FILE:
        path = Path(str(_execute(inquirer.text(message="Path to firmware file:"))))
        return WriteRequest(
            region_name=region_name,
            data=path.read_bytes(),
            artifact_id=f"local:{path}",
            artifact_support_status=SupportStatus.UNKNOWN,
        )

    picked_kind_str, picked_version = picked.split(":", 1)
    local_path = catalog_service.download(model_id, FirmwareKind(picked_kind_str), picked_version)
    return WriteRequest(
        region_name=region_name,
        data=local_path.read_bytes(),
        artifact_id=f"{model_id}:{picked_kind_str}:{picked_version}",
        artifact_support_status=SupportStatus.EXPERIMENTAL,
    )


def pick_firmware_writes(
    catalog_service: CatalogService, model_id: str, target: Target
) -> tuple[WriteRequest, ...]:
    region_choices = [
        Choice(value=r.name, name=f"{r.name} ({r.kind.value})") for r in target.regions
    ]
    selected = _execute(
        inquirer.checkbox(
            message=f"Which regions of {target.id} do you want to write?",
            choices=region_choices,
        )
    )
    region_names = list(selected) if isinstance(selected, list) else []
    if not region_names:
        return ()

    models = catalog_service.load_all()
    model_catalog = models.get(model_id)
    kind = _infer_firmware_kind(target)

    writes: list[WriteRequest] = []
    for region_name in region_names:
        write = _pick_one_firmware(catalog_service, model_id, model_catalog, kind, str(region_name))
        if write is not None:
            writes.append(write)
    return tuple(writes)


def pick_bool(message: str, *, default: bool = False) -> bool:
    return bool(_execute(inquirer.confirm(message=message, default=default)))


def pick_optional_text(message: str) -> str | None:
    text = str(_execute(inquirer.text(message=message))).strip()
    return text or None


def pick_optional_float(message: str) -> float | None:
    text = str(_execute(inquirer.text(message=message))).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError as exc:
        raise click.ClickException(f"invalid number: {text!r}") from exc


def pick_optional_bool_choice(message: str) -> bool | None:
    choices = [
        Choice(value=None, name="don't change"),
        Choice(value=True, name="activate"),
        Choice(value=False, name="deactivate"),
    ]
    result = _execute(inquirer.select(message=message, choices=choices))
    return result if isinstance(result, bool) else None


def pick_flash_options(
    catalog_service: CatalogService, model_id: str, target: Target
) -> FlashOptions:
    mass_erase = pick_bool("Mass-erase the whole target?", default=False)
    writes: tuple[WriteRequest, ...] = ()
    if not mass_erase or pick_bool("Also write firmware after the erase?", default=True):
        writes = pick_firmware_writes(catalog_service, model_id, target)
    skip_backup = pick_bool("Skip the pre-write backup (not recommended)?", default=False)
    serial_number = pick_optional_text("New serial number (blank = don't change):")
    activation = pick_optional_bool_choice("Change activation state?")
    mileage_km = pick_optional_float("New odometer value in km (blank = don't change):")
    # Only STM32F1 ESC targets have a factory UID register Better ScooterFlasher knows how to
    # read (see flashops/userdata_read.py); no point asking for a BLE/
    # other-family target where it can only fail.
    extract_uid = target.mcu.family == "STM32F1" and pick_bool(
        "Extract the chip's factory UID into the userdata?", default=False
    )
    force_mismatch = pick_bool("Force past a hardware-mismatch error if one occurs?", default=False)
    return FlashOptions(
        writes=writes,
        mass_erase=mass_erase,
        skip_backup=skip_backup,
        force_hardware_mismatch=force_mismatch,
        serial_number=serial_number,
        activation=activation,
        mileage_km=mileage_km,
        extract_uid=extract_uid,
    )


def pick_confirmations(tokens: list[str]) -> frozenset[str]:
    confirmed = set()
    for token in tokens:
        ok = pick_bool(f"Confirm: {_describe_confirmation(token)} [{token}]", default=False)
        if ok:
            confirmed.add(token)
    return frozenset(confirmed)


def pick_backup_dir(root: Path) -> Path:
    candidates = (
        sorted((p for p in root.iterdir() if p.is_dir()), reverse=True) if root.exists() else []
    )
    if not candidates:
        raise click.ClickException(f"no backups found under {root}")
    choices = [Choice(value=str(p), name=p.name) for p in candidates]
    picked = _execute(
        inquirer.fuzzy(message="Choose a backup:", choices=choices, max_height="70%", border=True)
    )
    return Path(str(picked))
