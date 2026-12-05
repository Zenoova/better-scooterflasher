"""Regression coverage for the exact original log-pattern-table mutation bug."""

from __future__ import annotations

import dataclasses

import pytest

from scooterflasher.backend.openocd.log_patterns import (
    DEFAULT_PATTERNS,
    LogPattern,
    MatchType,
    classify_line,
)


def test_critical_connection_error_is_classified() -> None:
    event = classify_line("Error: open failed")
    assert event is not None
    assert event.critical is True


def test_benign_info_line_is_not_critical() -> None:
    event = classify_line("Info : STLINK V2 found")
    assert event is not None
    assert event.critical is False


def test_unrecognized_line_returns_none() -> None:
    assert classify_line("some totally unrelated log line") is None


def test_catch_all_error_prefix_is_critical() -> None:
    event = classify_line("Error: some brand new failure text we've never seen")
    assert event is not None
    assert event.critical is True


def test_repeated_classification_of_multi_alternative_pattern_does_not_degrade() -> None:
    """The exact original bug: a pattern list like ["Mass erase complete",
    "mass erase complete"] got collapsed to whichever string was checked
    last, the first time *any* line was parsed, because the original code
    did `error['error'] = text` inside the alternatives loop. Every
    alternative must keep matching no matter how many lines were
    classified before it, including other multi-alternative patterns.
    """
    for _ in range(50):
        classify_line("Error: init mode failed (unable to connect to the target)")
        classify_line("Error: Error connecting DP: cannot read IDR")

    first = classify_line("Mass erase complete")
    second = classify_line("mass erase complete")
    assert first is not None and first.message == "Erased chip"
    assert second is not None and second.message == "Erased chip"


def test_pattern_table_is_frozen_and_cannot_be_mutated() -> None:
    pattern = DEFAULT_PATTERNS[0]
    with pytest.raises(dataclasses.FrozenInstanceError):
        pattern.alternatives = ("something else",)  # type: ignore[misc]


def test_custom_pattern_table_is_isolated_from_default() -> None:
    custom = (
        LogPattern(
            alternatives=("boom",),
            message="custom",
            match_type=MatchType.EQUALS,
            critical=True,
        ),
    )
    assert classify_line("boom", custom) is not None
    assert classify_line("boom", DEFAULT_PATTERNS) is None
