"""``scooterflasher catalogs list/update/validate`` — manage firmware catalog sources."""

from __future__ import annotations

import click

from scooterflasher.catalog.errors import CatalogError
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
    artifact_rows = [
        {
            "artifact_id": e.artifact.artifact_id,
            "source": e.source_name,
            "version": e.artifact.version,
            "support_status": e.artifact.support_status.value,
            "available": e.local_path is not None and e.local_path.exists(),
        }
        for e in sorted(merged.values(), key=lambda e: e.artifact.artifact_id)
    ]
    conflict_rows = [c.model_dump() for c in conflicts]

    lines = ["sources (highest precedence first):"]
    lines += [f"  - {s['name']} ({s['kind']}, priority={s['priority']})" for s in source_rows]
    lines.append(f"artifacts ({len(artifact_rows)}):")
    lines += [
        f"  - {a['artifact_id']} v{a['version']} from {a['source']} "
        f"[{a['support_status']}]{'' if a['available'] else ' (not downloaded)'}"
        for a in artifact_rows
    ]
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
