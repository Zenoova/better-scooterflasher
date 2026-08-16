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
