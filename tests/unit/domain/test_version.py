"""Regression coverage for semantic (not string) version comparison.

The original compared firmware versions as plain strings, so "1.9.0" < "1.10.0" would
evaluate incorrectly under naive string comparison ("1.10.0" < "1.9.0").
"""

from __future__ import annotations

import pytest

from scooterflasher.domain.version import InvalidVersion, SemanticVersion


def test_string_comparison_would_get_this_wrong_semver_gets_it_right() -> None:
    assert "1.10.0" < "1.9.0"  # sanity check: naive string order is wrong
    assert SemanticVersion("1.9.0") < SemanticVersion("1.10.0")


@pytest.mark.parametrize(
    ("lower", "higher"),
    [
        ("1.0.0", "2.0.0"),
        ("1.2.3", "1.3.0"),
        ("1.2.3", "1.2.4"),
        ("1.0.0-alpha", "1.0.0"),
        ("1.0.0-alpha", "1.0.0-alpha.1"),
        ("1.0.0-alpha.1", "1.0.0-alpha.beta"),
        ("1.0.0-alpha.beta", "1.0.0-beta"),
        ("1.0.0-beta", "1.0.0-beta.2"),
        ("1.0.0-beta.2", "1.0.0-beta.11"),
        ("1.0.0-rc.1", "1.0.0"),
    ],
)
def test_ordering_matches_semver_spec_examples(lower: str, higher: str) -> None:
    assert SemanticVersion(lower) < SemanticVersion(higher)


def test_build_metadata_is_ignored_for_comparison_and_equality() -> None:
    assert SemanticVersion("1.2.3+build.1") == SemanticVersion("1.2.3+build.2")
    assert not (SemanticVersion("1.2.3+build.1") < SemanticVersion("1.2.3+build.2"))


def test_v_prefix_is_accepted() -> None:
    assert SemanticVersion("v1.2.3") == SemanticVersion("1.2.3")


@pytest.mark.parametrize("raw", ["1.2", "1.2.3.4", "v1.2.3.", "abc", "", "1.02.3"])
def test_invalid_versions_are_rejected(raw: str) -> None:
    with pytest.raises(InvalidVersion):
        SemanticVersion(raw)


def test_try_parse_returns_none_instead_of_raising() -> None:
    assert SemanticVersion.try_parse("not-a-version") is None
    assert SemanticVersion.try_parse("1.2.3") == SemanticVersion("1.2.3")


def test_sorted_list_orders_correctly() -> None:
    versions = ["1.10.0", "1.2.0", "1.9.0", "2.0.0", "1.9.1"]
    ordered = sorted(SemanticVersion(v) for v in versions)
    assert [str(v) for v in ordered] == ["1.2.0", "1.9.0", "1.9.1", "1.10.0", "2.0.0"]
