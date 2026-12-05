"""Regression tests for the exact false-success bug documented in
docs/migration-from-scooterflasher.md: exit code ignored, undefined failure state on
empty output, and the last-line-dropped read/poll race. None of these
tests touch a real openocd binary — a fake Popen is injected instead.
"""

from __future__ import annotations

import subprocess

import pytest

from scooterflasher.backend.errors import BackendConnectionError, BackendTimeoutError
from scooterflasher.backend.openocd.runner import run_openocd


class FakeProcess:
    def __init__(
        self,
        *,
        stdout: bytes = b"",
        returncode: int = 0,
        raise_timeout: bool = False,
    ) -> None:
        self._stdout = stdout
        self.returncode = returncode
        self._raise_timeout = raise_timeout
        self.killed = False

    def communicate(self, timeout: float | None = None) -> tuple[bytes, None]:
        if self._raise_timeout:
            self._raise_timeout = False  # only raise once, like a real process would
            raise subprocess.TimeoutExpired(cmd="openocd", timeout=timeout or 0)
        return self._stdout, None

    def kill(self) -> None:
        self.killed = True


def _factory(process: FakeProcess):
    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        return process

    return factory


def test_success_when_exit_zero_and_clean_output() -> None:
    process = FakeProcess(stdout=b"Info : STLINK V2 found\nwrote 4096 bytes\n", returncode=0)
    result = run_openocd(["openocd"], popen_factory=_factory(process))
    assert result.succeeded is True
    assert result.exit_code == 0


def test_v1_regression_nonzero_exit_with_no_output_fails_cleanly() -> None:
    """The exact original bug: no stderr output at all plus a non-zero exit
    code used to leave an uninitialized `failed` variable (UnboundLocalError
    in the original) or, worse, be reported as success because only pattern-matched
    text was ever consulted. Here it must fail cleanly with no exception."""
    process = FakeProcess(stdout=b"", returncode=1)
    result = run_openocd(["openocd"], popen_factory=_factory(process))
    assert result.succeeded is False
    assert result.exit_code == 1
    assert result.events == ()


def test_v1_regression_nonzero_exit_is_never_masked_by_absence_of_error_text() -> None:
    process = FakeProcess(stdout=b"Info : STLINK V2 found\n", returncode=1)
    result = run_openocd(["openocd"], popen_factory=_factory(process))
    assert result.succeeded is False


def test_critical_log_line_fails_even_with_zero_exit_code() -> None:
    """Some OpenOCD failure paths still exit 0. Exit code alone is not
    sufficient either — a critical line must also fail the run."""
    process = FakeProcess(stdout=b"Error: open failed\n", returncode=0)
    result = run_openocd(["openocd"], popen_factory=_factory(process))
    assert result.succeeded is False
    assert result.critical_events


def test_benign_lines_with_zero_exit_succeed() -> None:
    process = FakeProcess(
        stdout=b"Info : STLINK V2 found\nMass erase complete\nwrote 100 bytes\n",
        returncode=0,
    )
    result = run_openocd(["openocd"], popen_factory=_factory(process))
    assert result.succeeded is True


def test_last_line_is_not_dropped() -> None:
    """The original read a line then called poll(); if the process exited exactly as
    it wrote its final (often most decisive) line, that line was read but
    never classified. communicate() reads to EOF, so the last line is
    always seen."""
    process = FakeProcess(stdout=b"Info : connecting\nError: open failed", returncode=1)
    result = run_openocd(["openocd"], popen_factory=_factory(process))
    assert any("open failed" in e.line for e in result.events)


def test_invalid_utf8_does_not_crash() -> None:
    process = FakeProcess(stdout=b"Info : ok\xff\xfe\nwrote 10 bytes\n", returncode=0)
    result = run_openocd(["openocd"], popen_factory=_factory(process))
    assert result.exit_code == 0
    assert result.raw_lines  # decoded with replacement, not raised


def test_timeout_raises_and_kills_process() -> None:
    process = FakeProcess(raise_timeout=True)
    with pytest.raises(BackendTimeoutError):
        run_openocd(["openocd"], timeout=0.01, popen_factory=_factory(process))
    assert process.killed is True


def test_missing_binary_raises_connection_error() -> None:
    def factory(argv, **kwargs):  # noqa: ANN001, ANN003
        raise OSError("no such file or directory")

    with pytest.raises(BackendConnectionError):
        run_openocd(["openocd-that-does-not-exist"], popen_factory=factory)
