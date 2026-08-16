"""Resolve --write/--artifact CLI flags into WriteRequests.

A raw local file (``--write``) is always treated as unverified/unknown
provenance, since there is no catalog record backing it; a catalog
artifact (``--artifact``) carries whatever support_status the catalog
declares for it. Neither ever triggers a network request: a remote
artifact that hasn't been downloaded via 'catalogs update' is simply
unavailable here.
"""

from __future__ import annotations

from pathlib import Path

import click

from scooterflasher.catalog.service import CatalogService
from scooterflasher.domain.enums import SupportStatus
from scooterflasher.flashops.plan import WriteRequest


def _split_spec(spec: str, flag: str) -> tuple[str, str]:
    region, sep, value = spec.partition("=")
    if not sep or not region or not value:
        raise click.ClickException(f"{flag} must be REGION=VALUE, got {spec!r}")
    return region, value


def resolve_writes(
    write_specs: tuple[str, ...],
    artifact_specs: tuple[str, ...],
    catalog_service: CatalogService,
) -> tuple[WriteRequest, ...]:
    writes: list[WriteRequest] = []

    for spec in write_specs:
        region, path_str = _split_spec(spec, "--write")
        path = Path(path_str)
        if not path.exists():
            raise click.ClickException(f"--write {spec!r}: no such file {path}")
        writes.append(
            WriteRequest(
                region_name=region,
                data=path.read_bytes(),
                artifact_id=f"local:{path}",
                artifact_support_status=SupportStatus.UNKNOWN,
            )
        )

    if artifact_specs:
        merged, _conflicts = catalog_service.load_all()
        for spec in artifact_specs:
            region, artifact_id = _split_spec(spec, "--artifact")
            entry = merged.get(artifact_id)
            if entry is None:
                raise click.ClickException(
                    f"unknown artifact_id {artifact_id!r}; run 'scooterflasher catalogs list'"
                )
            if entry.local_path is None or not entry.local_path.exists():
                raise click.ClickException(
                    f"artifact {artifact_id!r} is not cached locally; "
                    "run 'scooterflasher catalogs update' first"
                )
            writes.append(
                WriteRequest(
                    region_name=region,
                    data=entry.local_path.read_bytes(),
                    artifact_id=artifact_id,
                    artifact_support_status=entry.artifact.support_status,
                )
            )

    return tuple(writes)
