"""Semantic version parsing and comparison.

The original compared firmware versions as plain strings, which orders "1.9.0" after
"1.10.0". This module implements real semantic-version comparison
(https://semver.org) so catalog and profile version constraints behave
correctly.
"""

from __future__ import annotations

import re
from functools import total_ordering

_SEMVER_RE = re.compile(
    r"""^
    v?
    (?P<major>0|[1-9]\d*)\.
    (?P<minor>0|[1-9]\d*)\.
    (?P<patch>0|[1-9]\d*)
    (?:-(?P<prerelease>[0-9A-Za-z.-]+))?
    (?:\+(?P<build>[0-9A-Za-z.-]+))?
    $""",
    re.VERBOSE,
)


class InvalidVersion(ValueError):
    """Raised when a string is not a valid (optionally ``v``-prefixed) semver."""


@total_ordering
class SemanticVersion:
    """An immutable, comparable semantic version.

    Build metadata is parsed but excluded from comparison and equality per
    the semver spec (build metadata does not affect precedence).
    """

    __slots__ = ("major", "minor", "patch", "prerelease", "build", "_raw")

    major: int
    minor: int
    patch: int
    prerelease: str | None
    build: str | None
    _raw: str

    def __init__(self, raw: str) -> None:
        match = _SEMVER_RE.match(raw.strip())
        if not match:
            raise InvalidVersion(f"{raw!r} is not a valid semantic version")
        object.__setattr__(self, "_raw", raw)
        object.__setattr__(self, "major", int(match.group("major")))
        object.__setattr__(self, "minor", int(match.group("minor")))
        object.__setattr__(self, "patch", int(match.group("patch")))
        object.__setattr__(self, "prerelease", match.group("prerelease"))
        object.__setattr__(self, "build", match.group("build"))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("SemanticVersion is immutable")

    @classmethod
    def parse(cls, raw: str) -> SemanticVersion:
        return cls(raw)

    @classmethod
    def try_parse(cls, raw: str) -> SemanticVersion | None:
        try:
            return cls(raw)
        except InvalidVersion:
            return None

    @property
    def core(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def _prerelease_key(self) -> tuple[bool, tuple[object, ...]]:
        # A version without a prerelease is always greater than one with,
        # per semver §11.3.
        if self.prerelease is None:
            return (True, ())
        parts: list[tuple[int, int, str]] = []
        for ident in self.prerelease.split("."):
            if ident.isdigit():
                parts.append((0, int(ident), ""))
            else:
                parts.append((1, 0, ident))
        return (False, tuple(parts))

    def _sort_key(self) -> tuple[object, ...]:
        return (self.core, self._prerelease_key())

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SemanticVersion):
            return NotImplemented
        return self._sort_key() == other._sort_key()

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, SemanticVersion):
            return NotImplemented
        return self._sort_key() < other._sort_key()

    def __hash__(self) -> int:
        return hash(self._sort_key())

    def __str__(self) -> str:
        return self._raw

    def __repr__(self) -> str:
        return f"SemanticVersion({self._raw!r})"
