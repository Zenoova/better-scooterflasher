"""Errors raised by the catalog subsystem."""

from __future__ import annotations


class CatalogError(Exception):
    """Base class for catalog loading/download errors."""


class CatalogParseError(CatalogError):
    """A catalog YAML file failed to parse or validate."""


class DuplicateModelError(CatalogError):
    """Two catalog files declare the same model_id."""


class UnknownFirmwareError(CatalogError):
    """No cataloged entry matches the requested model/kind/version."""


class DownloadError(CatalogError):
    """A single URL fetch failed (timeout, retries exhausted, oversized
    response, or a non-HTTP(S) URL)."""


class AllMirrorsFailedError(CatalogError):
    """Every URL for a firmware version failed to download or verify."""
