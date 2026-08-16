"""Resolve --device/--target CLI flags against the device registry."""

from __future__ import annotations

import click

from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.registry.loader import DeviceRegistry, UnknownModelError


def resolve_profile(registry: DeviceRegistry, device: str) -> ScooterProfile:
    try:
        return registry.get(device)
    except UnknownModelError as exc:
        raise click.ClickException(
            f"{exc} (run 'scooterflasher devices list' to see supported model ids)"
        ) from exc


def resolve_target(profile: ScooterProfile, target_id: str | None) -> Target:
    if target_id is not None:
        for t in profile.targets:
            if t.id == target_id:
                return t
        known = ", ".join(t.id for t in profile.targets)
        raise click.ClickException(
            f"profile {profile.model_id!r} has no target {target_id!r}; known targets: {known}"
        )
    if len(profile.targets) == 1:
        return profile.targets[0]
    known = ", ".join(t.id for t in profile.targets)
    raise click.ClickException(
        f"profile {profile.model_id!r} has multiple targets ({known}); pass --target"
    )


def resolve_or_pick_profile(registry: DeviceRegistry, device: str | None) -> ScooterProfile:
    """Like resolve_profile(), but falls back to an interactive fuzzy-search
    picker when --device was omitted and a real terminal is attached."""
    if device is not None:
        return resolve_profile(registry, device)

    from scooterflasher.cli._wizard import is_interactive, pick_device

    if not is_interactive():
        raise click.ClickException(
            "--device is required (pass it explicitly; no interactive terminal detected)"
        )
    return pick_device(registry)


def resolve_or_pick_target(profile: ScooterProfile, target_id: str | None) -> Target:
    """Like resolve_target(), but falls back to an interactive select menu
    when --target was omitted, the profile has more than one target, and a
    real terminal is attached."""
    if target_id is not None or len(profile.targets) == 1:
        return resolve_target(profile, target_id)

    from scooterflasher.cli._wizard import is_interactive, pick_target

    if not is_interactive():
        return resolve_target(profile, target_id)  # raises the usual clear error
    return pick_target(profile)
