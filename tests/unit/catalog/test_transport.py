"""Tests for the one network-touching function in the catalog subsystem.

Mocks urllib at the boundary rather than hitting a real network.
"""

from __future__ import annotations

import io
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from scooterflasher.catalog.errors import DownloadError
from scooterflasher.catalog.transport import http_get


def _fake_response(body: bytes, *, content_length: str | None = None) -> MagicMock:
    response = MagicMock()
    response.read.side_effect = lambda n=-1: io.BytesIO(body).read(n)
    response.headers = {"Content-Length": content_length} if content_length else {}
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


def test_rejects_non_http_scheme() -> None:
    with pytest.raises(DownloadError, match="non-HTTP"):
        http_get("file:///etc/passwd")


def test_successful_fetch_returns_bytes() -> None:
    body = b"hello world"
    with patch("urllib.request.urlopen", return_value=_fake_response(body)):
        assert http_get("https://example.invalid/x") == body


def test_oversized_content_length_header_is_rejected_without_reading_body() -> None:
    response = _fake_response(b"x" * 10, content_length="99999999999")
    with (
        patch("urllib.request.urlopen", return_value=response),
        pytest.raises(DownloadError, match="max_bytes"),
    ):
        http_get("https://example.invalid/x", max_bytes=100)
    response.read.assert_not_called()


def test_oversized_body_without_content_length_is_rejected() -> None:
    response = _fake_response(b"x" * 1000)
    with (
        patch("urllib.request.urlopen", return_value=response),
        pytest.raises(DownloadError, match="max_bytes"),
    ):
        http_get("https://example.invalid/x", max_bytes=10)


def test_transient_error_is_retried_then_succeeds() -> None:
    good_response = _fake_response(b"ok")
    side_effects = [urllib.error.URLError("boom"), good_response]
    with (
        patch("urllib.request.urlopen", side_effect=side_effects),
        patch("time.sleep"),
    ):
        assert http_get("https://example.invalid/x", retries=3) == b"ok"


def test_exhausted_retries_raises_download_error() -> None:
    with (
        patch("urllib.request.urlopen", side_effect=urllib.error.URLError("boom")),
        patch("time.sleep"),
        pytest.raises(DownloadError, match="after 2 attempts"),
    ):
        http_get("https://example.invalid/x", retries=2)
