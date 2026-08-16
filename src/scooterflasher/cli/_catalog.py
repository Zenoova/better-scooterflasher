"""Build a CatalogService from the user's configured settings."""

from __future__ import annotations

from scooterflasher.catalog.service import CatalogService
from scooterflasher.config import paths
from scooterflasher.config.settings import Settings


def build_catalog_service(settings: Settings) -> CatalogService:
    return CatalogService(
        sources=list(settings.catalog_sources),
        cache_base=paths.catalog_cache_dir(),
    )
