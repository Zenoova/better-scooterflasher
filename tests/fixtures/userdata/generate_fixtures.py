#!/usr/bin/env python3
"""Regenerate the golden userdata binary fixtures in this directory.

Every fixture here is entirely synthetic: hand-constructed byte-for-byte
from the documented layout (see src/scooterflasher/userdata/esc.py and
nrf51_ble.py, and docs/migration-from-scooterflasher.md), not derived from any real
device or user's data. Run this script and commit its output whenever the
documented layout changes:

    python tests/fixtures/userdata/generate_fixtures.py
"""

from __future__ import annotations

from pathlib import Path

FIXTURES_DIR = Path(__file__).parent

ESC_LENGTH = 1023
ESC_MAGIC = bytes.fromhex("5C51EE07")


def _esc_blob(*, sn_offset: int, serial: bytes, mileage_ms: int, activated: bool) -> bytes:
    buf = bytearray(ESC_LENGTH)
    buf[:4] = ESC_MAGIC
    buf[sn_offset : sn_offset + len(serial)] = serial
    buf[82:86] = mileage_ms.to_bytes(4, "little")
    buf[59] = 8 if activated else 0
    buf[436:448] = bytes(range(12))  # synthetic 12-byte UID: 00 01 02 ... 0b
    return bytes(buf)


def _ble_blob(*, serial: bytes) -> bytes:
    buf = bytearray(23)
    buf[0:2] = bytes([0x55, 0xAA])
    buf[8 : 8 + len(serial)] = serial
    return bytes(buf)


FIXTURES = {
    # XIAOMI_DEV-group ESC userdata: 14-char SN at offset 32, activated,
    # 12345.678 km on the odometer.
    "esc_userdata_xiaomi_v1.bin": _esc_blob(
        sn_offset=32, serial=b"16133/00000000", mileage_ms=12_345_678, activated=True
    ),
    # XIAOMI_V2_DEV-group ESC userdata: 20-char SN at offset 168, not yet
    # activated, zero mileage.
    "esc_userdata_xiaomi_v2.bin": _esc_blob(
        sn_offset=168,
        serial=b"49316/CHAL0000000001",
        mileage_ms=0,
        activated=False,
    ),
    # BLE dashboard userdata: short synthetic serial.
    "ble_userdata_valid.bin": _ble_blob(serial=b"TESTSN123"),
}


def main() -> None:
    for name, data in FIXTURES.items():
        (FIXTURES_DIR / name).write_bytes(data)
        print(f"wrote {name} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
