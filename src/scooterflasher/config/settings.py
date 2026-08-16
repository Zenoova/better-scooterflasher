"""User-level configuration: catalog sources and default adapter settings.

Read from and written to ``config_dir()/settings.json`` atomically
(write-to-temp-then-rename) and always schema-validated on load, so a
partially written or hand-edited file fails loudly instead of being
silently accepted.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from scooterflasher.catalog.models import CatalogSourceConfig
from scooterflasher.config.paths import config_dir
from scooterflasher.domain.enums import AdapterKind

SETTINGS_FILENAME = "settings.json"


class SettingsError(Exception):
    """The settings file exists but failed to parse or validate."""


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    catalog_sources: tuple[CatalogSourceConfig, ...] = (
        CatalogSourceConfig(name="builtin", kind="builtin", location="", priority=0),
    )
    default_adapter: AdapterKind = AdapterKind.AUTO
    default_gpio_chip: int = 0
    default_gpio_swdio: int = 22
    default_gpio_swclk: int = 23
    default_clock_khz: int | None = None


def settings_path() -> Path:
    return config_dir() / SETTINGS_FILENAME


def load_settings() -> Settings:
    path = settings_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SettingsError(f"{path}: invalid JSON: {exc}") from exc
    try:
        return Settings.model_validate(data)
    except ValidationError as exc:
        raise SettingsError(f"{path}: failed schema validation: {exc}") from exc


def save_settings(settings: Settings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".tmp-{uuid.uuid4().hex}"
    tmp_path.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
    tmp_path.replace(path)
