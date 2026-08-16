"""``scooterflasher catalogs list/update/validate`` — manage firmware catalog sources."""

from __future__ import annotations

import click

from scooterflasher.catalog.errors import CatalogError
from scooterflasher.catalog.sources import format_source_label
from scooterflasher.cli._catalog import build_catalog_service
from scooterflasher.cli._errors import wrap_exception
from scooterflasher.cli._output import emit
from scooterflasher.config.settings import load_settings


@click.group()
def catalogs() -> None:
    """Manage explicit firmware/device catalog sources."""


@catalogs.command("list")
@click.pass_context
def catalogs_list(ctx: click.Context) -> None:
    """List configured catalog sources, merged artifacts, and their precedence."""
    settings = load_settings()
    service = build_catalog_service(settings)
    try:
        merged, conflicts = service.load_all()
    except CatalogError as exc:
        raise wrap_exception(exc) from exc

    source_rows = [
        {
            "name": s.name,
            "kind": s.kind,
            "location": s.location,
            "priority": s.priority,
            "enabled": s.enabled,
        }
        for s in sorted(service.sources, key=lambda s: (-s.priority, s.name))
    ]
    sorted_entries = sorted(merged.values(), key=lambda e: e.artifact.artifact_id)
    artifact_rows = [
        {
            "artifact_id": e.artifact.artifact_id,
            "source": e.source_name,
            "version": e.artifact.version,
            "support_status": e.artifact.support_status.value,
            "available": e.local_path is not None and e.local_path.exists(),
            "mirrors": [{"url": u, "label": format_source_label(u)} for u in e.mirrors],
        }
        for e in sorted_entries
    ]
    conflict_rows = [c.model_dump() for c in conflicts]

    lines = ["sources (highest precedence first):"]
    lines += [f"  - {s['name']} ({s['kind']}, priority={s['priority']})" for s in source_rows]
    lines.append(f"artifacts ({len(artifact_rows)}):")
    for entry in sorted_entries:
        available = entry.local_path is not None and entry.local_path.exists()
        lines.append(
            f"  - {entry.artifact.artifact_id} v{entry.artifact.version} from "
            f"{entry.source_name} [{entry.artifact.support_status.value}]"
            f"{'' if available else ' (not downloaded)'}"
        )
        lines += [f"      mirror: {format_source_label(u)}" for u in entry.mirrors]
    if conflict_rows:
        lines.append("conflicts:")
        lines += [f"  - {c['reason']}" for c in conflict_rows]

    emit(
        ctx,
        {"sources": source_rows, "artifacts": artifact_rows, "conflicts": conflict_rows},
        "\n".join(lines),
    )


@catalogs.command("update")
@click.argument("source_name")
@click.pass_context
def catalogs_update(ctx: click.Context, source_name: str) -> None:
    """Download and verify a remote catalog source's index (explicit action only)."""
    settings = load_settings()
    service = build_catalog_service(settings)
    try:
        path = service.update_remote_index(source_name)
    except CatalogError as exc:
        raise wrap_exception(exc) from exc
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    emit(ctx, {"source": source_name, "index_path": str(path)}, f"updated {source_name}: {path}")


@catalogs.command("download")
@click.argument("artifact_id")
@click.pass_context
def catalogs_download(ctx: click.Context, artifact_id: str) -> None:
    """Download one artifact's bytes (trying each mirror in order) into the local cache."""
    settings = load_settings()
    service = build_catalog_service(settings)
    try:
        merged, _conflicts = service.load_all()
    except CatalogError as exc:
        raise wrap_exception(exc) from exc

    entry = merged.get(artifact_id)
    if entry is None:
        raise click.ClickException(
            f"unknown artifact_id {artifact_id!r}; run 'scooterflasher catalogs list'"
        )

    try:
        path = service.download_artifact(entry)
    except CatalogError as exc:
        raise wrap_exception(exc) from exc

    emit(ctx, {"artifact_id": artifact_id, "path": str(path)}, f"downloaded {artifact_id}: {path}")


@catalogs.command("validate")
@click.pass_context
def catalogs_validate(ctx: click.Context) -> None:
    """Validate all configured catalog sources without downloading anything."""
    settings = load_settings()
    service = build_catalog_service(settings)
    try:
        merged, conflicts = service.load_all()
    except CatalogError as exc:
        emit(ctx, {"ok": False, "error": str(exc)}, f"FAIL  {exc}")
        ctx.exit(1)
        return

    ok = not conflicts
    text = f"OK    {len(merged)} artifacts, {len(conflicts)} conflict(s)"
    emit(ctx, {"ok": ok, "artifact_count": len(merged), "conflicts": len(conflicts)}, text)
    if not ok:
        ctx.exit(1)
