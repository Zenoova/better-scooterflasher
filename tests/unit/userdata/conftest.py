from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent.parent.parent / "fixtures" / "userdata"


@pytest.fixture
def esc_xiaomi_v1_blob() -> bytes:
    return (FIXTURES_DIR / "esc_userdata_xiaomi_v1.bin").read_bytes()


@pytest.fixture
def esc_xiaomi_v2_blob() -> bytes:
    return (FIXTURES_DIR / "esc_userdata_xiaomi_v2.bin").read_bytes()


@pytest.fixture
def ble_valid_blob() -> bytes:
    return (FIXTURES_DIR / "ble_userdata_valid.bin").read_bytes()
