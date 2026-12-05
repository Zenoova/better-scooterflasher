"""Run one OpenOCD subprocess invocation and interpret its result.

This is the fix for the original ScooterFlasher's false-success bug (see the audit in
docs/migration-from-scooterflasher.md). The original ``OpenOCD.run()``:

1. never checked the subprocess exit code at all — success was decided
   purely by whether any configured error string happened to appear in
   ``stderr``;
2. only initialized its ``failed`` flag inside ``if output:``, so a process
   that exited non-zero without printing any matching line left ``failed``
   undefined and crashed with ``UnboundLocalError`` instead of failing
   cleanly;
3. read a line and checked ``poll()`` in the wrong order, so the last line
   written right as the process exited could be read but never parsed.

``run_openocd`` below reads the complete merged stdout+stderr stream to
EOF via ``Popen.communicate()`` (so there is no read/poll race and no
partial-line issue), classifies every line against the immutable pattern
table, and only reports success when the *exit code is zero and no
critical pattern matched* — both are always explicitly checked, and
``events``/``succeeded`` are always well-defined even when the process
produced no output at all.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from scooterflasher.backend.errors import BackendConnectionError, BackendTimeoutError
from scooterflasher.backend.openocd.log_patterns import LogEvent, classify_line

PopenFactory = Callable[..., "subprocess.Popen[bytes]"]


@dataclass(frozen=True)
class RunResult:
    exit_code: int
    events: tuple[LogEvent, ...]
    raw_lines: tuple[str, ...]
    succeeded: bool

    @property
    def critical_events(self) -> tuple[LogEvent, ...]:
        return tuple(e for e in self.events if e.critical)


def run_openocd(
    argv: list[str],
    *,
    timeout: float = 60.0,
    popen_factory: PopenFactory = subprocess.Popen,
) -> RunResult:
    try:
        process = popen_factory(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as exc:
        raise BackendConnectionError(f"failed to launch openocd ({argv[0]!r}): {exc}") from exc

    try:
        stdout_bytes, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.communicate()  # reap the process so it doesn't become a zombie
        raise BackendTimeoutError(
            f"openocd did not complete within {timeout}s: {' '.join(argv)}"
        ) from exc

    exit_code = process.returncode
    text = stdout_bytes.decode("utf-8", errors="replace")
    raw_lines = tuple(line for line in text.splitlines() if line.strip())

    events: list[LogEvent] = []
    for line in raw_lines:
        event = classify_line(line)
        if event is not None:
            events.append(event)

    has_critical = any(e.critical for e in events)
    succeeded = exit_code == 0 and not has_critical

    return RunResult(
        exit_code=exit_code,
        events=tuple(events),
        raw_lines=raw_lines,
        succeeded=succeeded,
    )
