from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.catalog.entries import load_catalog_tree
from scooterflasher.catalog.errors import CatalogParseError, DuplicateModelError
from scooterflasher.domain.enums import FirmwareKind

VALID_MODEL_YAML = """
model_id: xiaomi-m365
name: Xiaomi Mi Electric Scooter (M365)
versions:
  - kind: drv
    version: "1.4.2"
    urls:
      - https://github.com/scooterhacking/firmware/raw/main/m365/drv-1.4.2.bin
      - https://mirror.example.com/m365-drv-1.4.2.bin
    sha256: "{sha}"
  - kind: ble
    version: "2.1.0"
    urls:
      - https://example.com/m365-ble-2.1.0.bin
""".format(sha="a" * 64)


def test_empty_root_returns_empty_dict(tmp_path: Path) -> None:
    assert load_catalog_tree(tmp_path / "does-not-exist") == {}


def test_load_single_model_file(tmp_path: Path) -> None:
    brand_dir = tmp_path / "xiaomi"
    brand_dir.mkdir()
    (brand_dir / "m365.yaml").write_text(VALID_MODEL_YAML)

    catalogs = load_catalog_tree(tmp_path)

    assert set(catalogs) == {"xiaomi-m365"}
    catalog = catalogs["xiaomi-m365"]
    assert catalog.name == "Xiaomi Mi Electric Scooter (M365)"
    assert len(catalog.versions) == 2
    drv = next(v for v in catalog.versions if v.kind == FirmwareKind.DRV)
    assert drv.version == "1.4.2"
    assert len(drv.urls) == 2
    assert drv.sha256 == "a" * 64
    ble = next(v for v in catalog.versions if v.kind == FirmwareKind.BLE)
    assert ble.sha256 is None


def test_finds_files_in_nested_brand_folders(tmp_path: Path) -> None:
    (tmp_path / "xiaomi").mkdir()
    (tmp_path / "xiaomi" / "m365.yaml").write_text(VALID_MODEL_YAML)
    (tmp_path / "ninebot").mkdir()
    (tmp_path / "ninebot" / "g2.yaml").write_text(
        VALID_MODEL_YAML.replace("xiaomi-m365", "ninebot-g2")
    )

    catalogs = load_catalog_tree(tmp_path)
    assert set(catalogs) == {"xiaomi-m365", "ninebot-g2"}


def test_duplicate_model_id_across_files_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text(VALID_MODEL_YAML)
    (tmp_path / "b.yaml").write_text(VALID_MODEL_YAML)
    with pytest.raises(DuplicateModelError):
        load_catalog_tree(tmp_path)


def test_duplicate_kind_version_within_one_file_is_rejected(tmp_path: Path) -> None:
    bad_yaml = """
model_id: xiaomi-m365
name: Test
versions:
  - kind: drv
    version: "1.0.0"
    urls: [https://example.com/a.bin]
  - kind: drv
    version: "1.0.0"
    urls: [https://example.com/b.bin]
"""
    (tmp_path / "m365.yaml").write_text(bad_yaml)
    with pytest.raises(CatalogParseError, match="more than once"):
        load_catalog_tree(tmp_path)


def test_malformed_yaml_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "bad.yaml").write_text("model_id: [unterminated")
    with pytest.raises(CatalogParseError):
        load_catalog_tree(tmp_path)


def test_missing_urls_is_rejected(tmp_path: Path) -> None:
    bad_yaml = """
model_id: xiaomi-m365
name: Test
versions:
  - kind: drv
    version: "1.0.0"
    urls: []
"""
    (tmp_path / "m365.yaml").write_text(bad_yaml)
    with pytest.raises(CatalogParseError):
        load_catalog_tree(tmp_path)


def test_non_http_url_is_rejected(tmp_path: Path) -> None:
    bad_yaml = """
model_id: xiaomi-m365
name: Test
versions:
  - kind: drv
    version: "1.0.0"
    urls: ["ftp://example.com/a.bin"]
"""
    (tmp_path / "m365.yaml").write_text(bad_yaml)
    with pytest.raises(CatalogParseError):
        load_catalog_tree(tmp_path)


def test_invalid_kind_is_rejected(tmp_path: Path) -> None:
    bad_yaml = """
model_id: xiaomi-m365
name: Test
versions:
  - kind: not-a-real-kind
    version: "1.0.0"
    urls: ["https://example.com/a.bin"]
"""
    (tmp_path / "m365.yaml").write_text(bad_yaml)
    with pytest.raises(CatalogParseError):
        load_catalog_tree(tmp_path)


def test_bad_semver_is_rejected(tmp_path: Path) -> None:
    bad_yaml = """
model_id: xiaomi-m365
name: Test
versions:
  - kind: drv
    version: "not-a-version"
    urls: ["https://example.com/a.bin"]
"""
    (tmp_path / "m365.yaml").write_text(bad_yaml)
    with pytest.raises(CatalogParseError):
        load_catalog_tree(tmp_path)


def test_bad_sha256_is_rejected(tmp_path: Path) -> None:
    bad_yaml = """
model_id: xiaomi-m365
name: Test
versions:
  - kind: drv
    version: "1.0.0"
    urls: ["https://example.com/a.bin"]
    sha256: "not-hex"
"""
    (tmp_path / "m365.yaml").write_text(bad_yaml)
    with pytest.raises(CatalogParseError):
        load_catalog_tree(tmp_path)
