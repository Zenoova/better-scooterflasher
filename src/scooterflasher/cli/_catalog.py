"""Build a CatalogService pointed at the bundled catalog and the user's
download cache. Nothing about the catalog itself is user-configurable."""

from __future__ import annotations

from scooterflasher.catalog.service import CatalogService
from scooterflasher.config import paths


def build_catalog_service() -> CatalogService:
    return CatalogService(cache_base=paths.catalog_cache_dir())
