"""Errors raised by the catalog subsystem."""

from __future__ import annotations


class CatalogError(Exception):
    """Base class for catalog loading/download errors."""


class CatalogParseError(CatalogError):
    """A catalog index file failed to parse or validate."""


class ChecksumMismatchError(CatalogError):
    """A resolved artifact's bytes did not match its recorded sha256."""


class ArtifactNotCachedError(CatalogError):
    """A remote artifact's bytes are not available locally.

    Never fetched implicitly — the caller must run an explicit download
    (``catalogs update``) first.
    """


class DownloadError(CatalogError):
    """An explicit artifact download failed (timeout, retries exhausted,
    oversized response, or a checksum mismatch after transfer)."""


class AllMirrorsFailedError(CatalogError):
    """Every configured mirror for an artifact failed to download."""
