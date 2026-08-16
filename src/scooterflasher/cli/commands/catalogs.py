"""``scooterflasher catalogs list/validate/download`` — inspect the bundled firmware catalog."""

from __future__ import annotations

import click

from scooterflasher.catalog.errors import CatalogError
from scooterflasher.catalog.sources import format_source_label
from scooterflasher.cli._catalog import build_catalog_service
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.domain.enums import FirmwareKind


@click.group()
def catalogs() -> None:
    """Inspect the bundled firmware catalog (maintained in this repository only)."""


@catalogs.command("list")
@click.pass_context
def catalogs_list(ctx: click.Context) -> None:
    """List every cataloged model and firmware version."""
    service = build_catalog_service()
    try:
        models = service.load_all()
    except CatalogError as exc:
        raise wrap_exception(exc) from exc

    rows = [
        {
            "model_id": model_id,
            "name": catalog.name,
            "kind": entry.kind.value,
            "version": entry.version,
            "mirrors": [format_source_label(u) for u in entry.urls],
            "has_sha256": entry.sha256 is not None,
        }
        for model_id, catalog in sorted(models.items())
        for entry in catalog.versions
    ]

    lines = [f"models ({len(models)}), firmware entries ({len(rows)}):"]
    for model_id, catalog in sorted(models.items()):
        lines.append(f"  {model_id} — {catalog.name}")
        for entry in catalog.versions:
            hash_note = "" if entry.sha256 else " (no sha256)"
            lines.append(f"    {entry.kind.value:<4} {entry.version}{hash_note}")
            lines += [f"      mirror: {format_source_label(u)}" for u in entry.urls]

    emit(ctx, {"models": len(models), "entries": rows}, "\n".join(lines))


@catalogs.command("validate")
@click.pass_context
def catalogs_validate(ctx: click.Context) -> None:
    """Validate every catalog file without downloading anything."""
    service = build_catalog_service()
    try:
        models = service.load_all()
    except CatalogError as exc:
        emit(ctx, {"ok": False, "error": str(exc)}, f"FAIL  {exc}")
        ctx.exit(1)
        return

    entry_count = sum(len(c.versions) for c in models.values())
    text = f"OK    {len(models)} models, {entry_count} firmware entries"
    emit(ctx, {"ok": True, "model_count": len(models), "entry_count": entry_count}, text)


@catalogs.command("download")
@click.argument("model_id")
@click.argument("kind", type=click.Choice([k.value for k in FirmwareKind]))
@click.argument("version")
@click.pass_context
def catalogs_download(ctx: click.Context, model_id: str, kind: str, version: str) -> None:
    """Download one cataloged firmware version's bytes (trying each mirror in order)."""
    service = build_catalog_service()
    try:
        path = service.download(model_id, FirmwareKind(kind), version)
    except CatalogError as exc:
        raise wrap_exception(exc) from exc

    emit(
        ctx,
        {"model_id": model_id, "kind": kind, "version": version, "path": str(path)},
        f"downloaded {model_id} {kind} {version}: {path}",
    )
