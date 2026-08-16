"""Load the bundled brand/model firmware catalog tree.

Every ``*.yaml``/``*.yml`` file under the catalog root is one model's
``ModelFirmwareCatalog`` (see ``catalog/models.py`` and that directory's
own README for the schema and the brand-folder convention). This module
only ever reads from the bundled, version-controlled tree — there is no
user-configurable catalog directory.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from scooterflasher.catalog.errors import CatalogParseError, DuplicateModelError
from scooterflasher.catalog.models import ModelFirmwareCatalog


def _load_one_file(path: Path) -> ModelFirmwareCatalog:
    try:
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CatalogParseError(f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CatalogParseError(f"{path}: expected a YAML mapping at the top level")
    try:
        return ModelFirmwareCatalog.model_validate(data)
    except ValidationError as exc:
        raise CatalogParseError(f"{path}: failed validation: {exc}") from exc


def load_catalog_tree(root: Path) -> dict[str, ModelFirmwareCatalog]:
    """Parse every model file under ``root`` (recursively), keyed by model_id.

    Raises DuplicateModelError if two files declare the same model_id -
    that's always a mistake, never a precedence question, since this is a
    single bundled tree with one file per model.
    """
    if not root.exists():
        return {}

    catalogs: dict[str, ModelFirmwareCatalog] = {}
    seen_paths: dict[str, Path] = {}
    for path in sorted(root.rglob("*.yaml")) + sorted(root.rglob("*.yml")):
        catalog = _load_one_file(path)
        if catalog.model_id in catalogs:
            raise DuplicateModelError(
                f"model_id {catalog.model_id!r} is declared in both "
                f"{seen_paths[catalog.model_id]} and {path}"
            )
        catalogs[catalog.model_id] = catalog
        seen_paths[catalog.model_id] = path
    return catalogs
