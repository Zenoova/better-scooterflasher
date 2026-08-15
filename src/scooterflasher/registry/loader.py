"""Load, validate, and index device profiles from YAML data files."""

from __future__ import annotations

from collections.abc import Iterator
from importlib import resources
from pathlib import Path

import yaml
from pydantic import ValidationError

from scooterflasher.domain.models import ScooterProfile


class RegistryError(Exception):
    """Base class for registry loading/validation errors."""


class ProfileParseError(RegistryError):
    """A single profile file failed to parse or validate."""

    def __init__(self, path: Path | str, cause: Exception) -> None:
        self.path = path
        self.cause = cause
        super().__init__(f"{path}: {cause}")


class DuplicateModelIdError(RegistryError):
    def __init__(self, model_id: str, paths: tuple[Path | str, ...]) -> None:
        self.model_id = model_id
        self.paths = paths
        super().__init__(f"model_id {model_id!r} is defined more than once: {paths}")


class AliasCollisionError(RegistryError):
    def __init__(self, alias: str, existing_owner: str, new_owner: str) -> None:
        self.alias = alias
        self.existing_owner = existing_owner
        self.new_owner = new_owner
        super().__init__(
            f"alias {alias!r} on profile {new_owner!r} collides with "
            f"existing model_id/alias owned by {existing_owner!r}"
        )


class UnknownModelError(RegistryError):
    def __init__(self, model_id_or_alias: str) -> None:
        self.model_id_or_alias = model_id_or_alias
        super().__init__(f"no profile found for model id or alias {model_id_or_alias!r}")


def parse_profile_file(path: Path) -> ScooterProfile:
    """Parse and validate a single profile YAML file. Raises ProfileParseError."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ProfileParseError(path, exc) from exc
    try:
        return ScooterProfile.model_validate(raw)
    except ValidationError as exc:
        raise ProfileParseError(path, exc) from exc


class DeviceRegistry:
    """An immutable, validated collection of device profiles.

    Construction fails on any duplicate model_id or alias collision so an
    ambiguous registry can never be loaded silently.
    """

    def __init__(self, profiles: dict[str, ScooterProfile]) -> None:
        self._profiles = profiles
        self._lookup: dict[str, str] = {}
        for model_id, profile in profiles.items():
            self._lookup[model_id] = model_id
            for alias in profile.aliases:
                if alias in self._lookup:
                    raise AliasCollisionError(alias, self._lookup[alias], model_id)
                self._lookup[alias] = model_id

    @classmethod
    def from_profiles(cls, profiles: list[ScooterProfile]) -> DeviceRegistry:
        by_id: dict[str, list[ScooterProfile]] = {}
        for p in profiles:
            by_id.setdefault(p.model_id, []).append(p)
        duplicates = {mid: ps for mid, ps in by_id.items() if len(ps) > 1}
        if duplicates:
            model_id, dupes = next(iter(duplicates.items()))
            raise DuplicateModelIdError(model_id, tuple(p.model_id for p in dupes))
        return cls({p.model_id: p for p in profiles})

    @classmethod
    def from_directory(cls, directory: Path) -> DeviceRegistry:
        paths = sorted(directory.glob("*.yaml"))
        profiles = [parse_profile_file(p) for p in paths]
        return cls.from_profiles(profiles)

    @classmethod
    def load_builtin(cls) -> DeviceRegistry:
        """Load the profiles bundled with the installed package."""
        package_dir = resources.files("scooterflasher.registry") / "profiles"
        with resources.as_file(package_dir) as directory:
            return cls.from_directory(directory)

    def get(self, model_id_or_alias: str) -> ScooterProfile:
        model_id = self._lookup.get(model_id_or_alias)
        if model_id is None:
            raise UnknownModelError(model_id_or_alias)
        return self._profiles[model_id]

    def __contains__(self, model_id_or_alias: str) -> bool:
        return model_id_or_alias in self._lookup

    def __iter__(self) -> Iterator[ScooterProfile]:
        return iter(self._profiles.values())

    def __len__(self) -> int:
        return len(self._profiles)

    def all(self) -> tuple[ScooterProfile, ...]:
        return tuple(self._profiles.values())
