"""Resolve --write/--artifact CLI flags into WriteRequests.

A raw local file (``--write``) is always treated as unverified/unknown
provenance, since it's never recorded in the catalog. A catalog artifact
(``--artifact region=kind:version``) is resolved against the current
profile's model_id in the bundled catalog and downloaded on the spot if
not already cached — passing ``--artifact`` is itself the explicit user
action that permits the download.
"""

from __future__ import annotations

from pathlib import Path

import click

from scooterflasher.catalog.errors import CatalogError
from scooterflasher.catalog.service import CatalogService
from scooterflasher.domain.enums import FirmwareKind, SupportStatus
from scooterflasher.flashops.plan import WriteRequest


def _split_spec(spec: str, flag: str, sep: str = "=") -> tuple[str, str]:
    left, found_sep, right = spec.partition(sep)
    if not found_sep or not left or not right:
        raise click.ClickException(f"{flag} must be REGION{sep}VALUE, got {spec!r}")
    return left, right


def resolve_writes(
    write_specs: tuple[str, ...],
    artifact_specs: tuple[str, ...],
    model_id: str,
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

    for spec in artifact_specs:
        region, kind_version = _split_spec(spec, "--artifact")
        kind_str, version = _split_spec(kind_version, "--artifact", sep=":")
        try:
            kind = FirmwareKind(kind_str)
        except ValueError as exc:
            allowed = ", ".join(k.value for k in FirmwareKind)
            raise click.ClickException(
                f"--artifact {spec!r}: kind must be one of {allowed}"
            ) from exc

        try:
            path = catalog_service.download(model_id, kind, version)
        except CatalogError as exc:
            raise click.ClickException(str(exc)) from exc

        writes.append(
            WriteRequest(
                region_name=region,
                data=path.read_bytes(),
                artifact_id=f"{model_id}:{kind.value}:{version}",
                artifact_support_status=SupportStatus.EXPERIMENTAL,
            )
        )

    return tuple(writes)
