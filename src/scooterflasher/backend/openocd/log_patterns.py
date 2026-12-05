"""Classify one line of OpenOCD output.

The original ScooterFlasher's ``parse_logs``/``OPENOCD_ERRORS`` had a real bug found
during the audit: for any pattern whose ``error`` value was a list of
alternative strings, the loop did ``error['error'] = text`` on every check,
permanently overwriting the pattern's alternatives with whichever string it
last happened to compare against — for the remainder of the process, that
pattern could then only ever match the one leftover string. This module
fixes that by making every pattern a frozen dataclass with a ``tuple`` of
alternatives: there is no attribute to reassign, so the table cannot decay
while it's being used to parse output, this run or any other.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class MatchType(Enum):
    EQUALS = "equals"
    STARTS = "starts"
    CONTAINS = "contains"


@dataclass(frozen=True)
class LogPattern:
    alternatives: tuple[str, ...]
    message: str
    match_type: MatchType
    critical: bool


@dataclass(frozen=True)
class LogEvent:
    line: str
    message: str
    critical: bool


def _matches(alternative: str, line: str, match_type: MatchType) -> bool:
    if match_type is MatchType.EQUALS:
        return line == alternative
    if match_type is MatchType.STARTS:
        return line.startswith(alternative)
    return alternative in line


# Ported from the original ScooterFlasher's OPENOCD_ERRORS / the fork's GPIO-adapter
# additions (better-scooterflasher-fork commit 10e16e2). The final
# catch-all pattern relies on ordering (it must be checked last), same as
# in the original — classify_line() below preserves that by checking patterns in
# table order and stopping at the first critical match.
DEFAULT_PATTERNS: tuple[LogPattern, ...] = (
    LogPattern(
        alternatives=("Error: open failed",),
        message="Could not open the adapter (check wiring/permissions)",
        match_type=MatchType.EQUALS,
        critical=True,
    ),
    LogPattern(
        alternatives=("Info : STLINK", "Info : Linux GPIOD"),
        message="Found adapter",
        match_type=MatchType.STARTS,
        critical=False,
    ),
    LogPattern(
        alternatives=(
            "Error: init mode failed (unable to connect to the target)",
            "Error: Error connecting DP: cannot read IDR",
        ),
        message="Could not connect to target",
        match_type=MatchType.EQUALS,
        critical=True,
    ),
    LogPattern(
        alternatives=("dumped 12 bytes",),
        message="Got UID for activation",
        match_type=MatchType.STARTS,
        critical=False,
    ),
    LogPattern(
        alternatives=("Mass erase complete", "mass erase complete"),
        message="Erased chip",
        match_type=MatchType.CONTAINS,
        critical=False,
    ),
    LogPattern(
        alternatives=("stm32x unlocked.", "A reset or power cycle"),
        message="Disabled read-out protection",
        match_type=MatchType.EQUALS,
        critical=False,
    ),
    LogPattern(
        alternatives=("wrote", "** Programming Finished **"),
        message="Wrote data",
        match_type=MatchType.STARTS,
        critical=False,
    ),
    LogPattern(
        alternatives=(
            "Error: error waiting for target flash write algorithm",
            "Error: error writing to flash ",
            "Error: Failed to write to nrf5 flash",
            "Error: Failed to enable read-only operation",
        ),
        message="Error writing to flash (target disconnected?)",
        match_type=MatchType.STARTS,
        critical=True,
    ),
    LogPattern(
        alternatives=("Error: jtag status contains invalid mode value - communication failure",),
        message="Lost connection",
        match_type=MatchType.EQUALS,
        critical=True,
    ),
    LogPattern(
        alternatives=("Error: timed out while waiting for target halted",),
        message="Halt timed out (expected when unlocking some GD32 parts)",
        match_type=MatchType.EQUALS,
        critical=False,
    ),
    # The historical Xiaomi 4 Pro Plus / AT32 failure class this project's
    # audit flagged as *inferred, not documented* in either reference repo:
    # examine-time hooks on modern OpenOCD failing because vendored Tcl used
    # the removed `mem2array` command. We don't have a confirmed log string
    # for it, so we don't fabricate one here; see docs/migration-from-scooterflasher.md.
    LogPattern(
        alternatives=("Error",),
        message="Unknown error, check logs",
        match_type=MatchType.STARTS,
        critical=True,
    ),
)


def classify_line(
    line: str, patterns: tuple[LogPattern, ...] = DEFAULT_PATTERNS
) -> LogEvent | None:
    """Classify one line of OpenOCD stderr/stdout output.

    Returns None for lines that match no known pattern (still worth
    logging verbatim, just not otherwise meaningful). Never mutates
    ``patterns`` — see the module docstring.
    """
    for pattern in patterns:
        for alternative in pattern.alternatives:
            if _matches(alternative, line, pattern.match_type):
                return LogEvent(line=line, message=pattern.message, critical=pattern.critical)
    return None
