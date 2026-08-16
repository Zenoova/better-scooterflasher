from __future__ import annotations

from pathlib import Path

from scooterflasher.diagnostics import run_checks


def test_run_checks_reports_python_and_version(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    checks = run_checks()
    names = {c.name for c in checks}
    assert "python-version" in names
    assert "scooterflasher-version" in names
    assert "openocd" in names
    assert {"config-dir", "cache-dir", "data-dir", "backup-dir", "log-dir"} <= names


def test_run_checks_python_version_is_ok_on_this_interpreter(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
    checks = run_checks()
    python_check = next(c for c in checks if c.name == "python-version")
    assert python_check.ok is True
