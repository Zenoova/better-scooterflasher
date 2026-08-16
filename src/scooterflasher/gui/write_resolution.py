"""Turn a GUI firmware selection into a WriteRequest.

Deliberately not a Qt widget and not built on cli._writes (which raises
click.ClickException and is private to the CLI package) - this is the
same REGION -> {local file, cataloged artifact} resolution the CLI's
--write/--artifact flags perform, reimplemented as plain functions so
GUI widgets can call it directly. artifact_id and support-status
conventions (local:<path>, UNKNOWN vs <model>:<kind>:<version>,
EXPERIMENTAL) are kept identical to cli._writes.resolve_writes so a
report produced by the GUI reads the same way as one produced by the
CLI.
"""

from __future__ import annotations

from pathlib import Path

from scooterflasher.catalog.service import CatalogService, FetchFn
from scooterflasher.catalog.transport import DEFAULT_MAX_BYTES, http_get
from scooterflasher.domain.enums import FirmwareKind, SupportStatus
from scooterflasher.flashops.plan import WriteRequest


def resolve_local_write(region_name: str, path: Path) -> WriteRequest:
    return WriteRequest(
        region_name=region_name,
        data=path.read_bytes(),
        artifact_id=f"local:{path}",
        artifact_support_status=SupportStatus.UNKNOWN,
    )


def resolve_catalog_write(
    region_name: str,
    model_id: str,
    kind: FirmwareKind,
    version: str,
    catalog_service: CatalogService,
    *,
    fetch: FetchFn = http_get,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> WriteRequest:
    path = catalog_service.download(model_id, kind, version, fetch=fetch, max_bytes=max_bytes)
    return WriteRequest(
        region_name=region_name,
        data=path.read_bytes(),
        artifact_id=f"{model_id}:{kind.value}:{version}",
        artifact_support_status=SupportStatus.EXPERIMENTAL,
    )
