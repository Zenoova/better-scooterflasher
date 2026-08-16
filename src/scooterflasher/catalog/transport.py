"""The one place in the catalog subsystem allowed to make a network request.

Only called from an explicit ``catalogs update`` / artifact download action
— never from a normal offline flash/backup/plan/verify/restore operation or
on import.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request

from scooterflasher.catalog.errors import DownloadError

DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_BYTES = 200 * 1024 * 1024  # 200MB: generous for any realistic firmware image
DEFAULT_RETRIES = 3


def http_get(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    retries: int = DEFAULT_RETRIES,
) -> bytes:
    """Fetch ``url``, aborting if the response exceeds ``max_bytes``.

    Retries transient network errors up to ``retries`` times with a short
    linear backoff; never retries an oversized-response abort, since that is
    not a transient failure.
    """
    if not url.startswith(("https://", "http://")):
        raise DownloadError(f"refusing to fetch non-HTTP(S) URL: {url!r}")

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "scooterflasher/2"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content_length = response.headers.get("Content-Length")
                if content_length is not None and int(content_length) > max_bytes:
                    raise DownloadError(
                        f"{url}: declared Content-Length {content_length} exceeds "
                        f"max_bytes={max_bytes}"
                    )
                data: bytes = response.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise DownloadError(f"{url}: response exceeded max_bytes={max_bytes}")
                return data
        except DownloadError:
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(0.5 * attempt)

    raise DownloadError(f"failed to fetch {url} after {retries} attempts: {last_error}")
