from __future__ import annotations

import hashlib
from pathlib import Path

from scooterflasher.catalog.errors import DownloadError
from scooterflasher.catalog.service import CatalogService
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.catalog_tab import CatalogTab

MODEL_YAML = """
model_id: xiaomi-m365
name: Xiaomi Mi Electric Scooter (M365)
versions:
  - kind: drv
    version: "1.0.0"
    urls: ["{url}"]
    sha256: "{sha}"
"""


def _state_with_catalog(tmp_path: Path, *, url: str, sha: str) -> AppState:
    entries_root = tmp_path / "entries"
    entries_root.mkdir()
    (entries_root / "m365.yaml").write_text(MODEL_YAML.format(url=url, sha=sha))

    state = AppState()
    state.catalog_service = CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root)
    return state


def test_tree_lists_models_and_versions(qtbot, tmp_path: Path) -> None:
    digest = hashlib.sha256(b"\x01" * 8).hexdigest()
    state = _state_with_catalog(tmp_path, url="https://example.invalid/a.bin", sha=digest)
    tab = CatalogTab(state)
    qtbot.addWidget(tab)

    assert tab.tree.topLevelItemCount() == 1
    model_item = tab.tree.topLevelItem(0)
    assert "xiaomi-m365" in model_item.text(0)
    assert model_item.childCount() == 1
    assert "1.0.0" in model_item.child(0).text(0)


def test_download_button_disabled_until_version_selected(qtbot, tmp_path: Path) -> None:
    digest = hashlib.sha256(b"\x01" * 8).hexdigest()
    state = _state_with_catalog(tmp_path, url="https://example.invalid/a.bin", sha=digest)
    tab = CatalogTab(state)
    qtbot.addWidget(tab)

    assert tab.download_button.isEnabled() is False

    model_item = tab.tree.topLevelItem(0)
    version_item = model_item.child(0)
    tab.tree.setCurrentItem(version_item)
    assert tab.download_button.isEnabled() is True

    tab.tree.setCurrentItem(model_item)
    assert tab.download_button.isEnabled() is False


def test_download_success_logs_saved_path(qtbot, tmp_path: Path) -> None:
    data = b"\x01" * 8
    digest = hashlib.sha256(data).hexdigest()
    cache_dir = tmp_path / "cache"

    def fake_fetch(_url: str) -> bytes:
        return data

    entries_root = tmp_path / "entries"
    entries_root.mkdir()
    (entries_root / "m365.yaml").write_text(
        MODEL_YAML.format(url="https://example.invalid/a.bin", sha=digest)
    )
    state = AppState()
    state.catalog_service = CatalogService(cache_base=cache_dir, entries_root=entries_root)
    # Monkeypatch the download's fetch function via a thin wrapper so the
    # test never performs real network I/O.
    original_download = state.catalog_service.download

    def patched_download(model_id: str, kind: object, version: str, **_ignored: object) -> Path:
        return original_download(model_id, kind, version, fetch=fake_fetch)

    state.catalog_service.download = patched_download  # type: ignore[method-assign]

    tab = CatalogTab(state)
    qtbot.addWidget(tab)

    version_item = tab.tree.topLevelItem(0).child(0)
    tab.tree.setCurrentItem(version_item)
    tab.download_button.click()

    qtbot.waitUntil(lambda: "Saved to" in tab.log.toPlainText(), timeout=2000)
    assert (cache_dir / "xiaomi-m365" / "drv-1.0.0.bin").exists()


def test_download_failure_logs_the_error(qtbot, tmp_path: Path) -> None:
    state = _state_with_catalog(tmp_path, url="https://example.invalid/a.bin", sha="0" * 64)

    def failing_fetch(_url: str) -> bytes:
        raise DownloadError("simulated network failure")

    original_download = state.catalog_service.download

    def patched_download(model_id: str, kind: object, version: str, **_ignored: object) -> Path:
        return original_download(model_id, kind, version, fetch=failing_fetch)

    state.catalog_service.download = patched_download  # type: ignore[method-assign]

    tab = CatalogTab(state)
    qtbot.addWidget(tab)

    version_item = tab.tree.topLevelItem(0).child(0)
    tab.tree.setCurrentItem(version_item)
    tab.download_button.click()

    qtbot.waitUntil(lambda: "Error:" in tab.log.toPlainText(), timeout=2000)
