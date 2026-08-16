"""Force the offscreen Qt platform for the whole gui test package, so these
tests run in CI/sandboxes with no real display. Must be set before
anything creates a QApplication (pytest-qt's own qapp/qtbot fixtures
included), hence doing it at conftest import time rather than in a
fixture.
"""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _hermetic_scooterflasher_home(tmp_path, monkeypatch):
    """AppState touches real config/cache paths via platformdirs unless
    overridden; keep every gui test hermetic the same way CLI tests are."""
    monkeypatch.setenv("SCOOTERFLASHER_HOME", str(tmp_path))
