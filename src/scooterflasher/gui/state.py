"""Shared application state.

One instance, owned by the main window and passed to every tab: the
device registry, the catalog service, and the currently selected profile/
target/adapter configuration. Tabs read from and mutate this instead of
each re-deriving their own copy, so every tab stays in sync when the
device/target/adapter selection changes.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from scooterflasher.backend.openocd.adapters import AdapterConfig
from scooterflasher.catalog.service import CatalogService
from scooterflasher.config import paths
from scooterflasher.config.settings import Settings, load_settings
from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.registry.loader import DeviceRegistry


class AppState(QObject):
    profile_changed = Signal(object)  # ScooterProfile | None
    target_changed = Signal(object)  # Target | None
    adapter_config_changed = Signal(object)  # AdapterConfig
    allow_clone_chip_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.registry: DeviceRegistry = DeviceRegistry.load_builtin()
        self.settings: Settings = load_settings()
        self.catalog_service: CatalogService = CatalogService(cache_base=paths.catalog_cache_dir())
        self._profile: ScooterProfile | None = None
        self._target: Target | None = None
        self._adapter_config = AdapterConfig(kind=self.settings.default_adapter)
        self._allow_clone_chip = False

    @property
    def profile(self) -> ScooterProfile | None:
        return self._profile

    def set_profile(self, profile: ScooterProfile | None) -> None:
        self._profile = profile
        auto_target = (
            profile.targets[0] if profile is not None and len(profile.targets) == 1 else None
        )
        self._target = auto_target
        self.profile_changed.emit(profile)
        self.target_changed.emit(auto_target)

    @property
    def target(self) -> Target | None:
        return self._target

    def set_target(self, target: Target | None) -> None:
        self._target = target
        self.target_changed.emit(target)

    @property
    def adapter_config(self) -> AdapterConfig:
        return self._adapter_config

    def set_adapter_config(self, config: AdapterConfig) -> None:
        self._adapter_config = config
        self.adapter_config_changed.emit(config)

    @property
    def allow_clone_chip(self) -> bool:
        return self._allow_clone_chip

    def set_allow_clone_chip(self, allow: bool) -> None:
        self._allow_clone_chip = allow
        self.allow_clone_chip_changed.emit(allow)
