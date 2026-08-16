from __future__ import annotations

import pytest

from scooterflasher.userdata import nrf51_ble as ble
from scooterflasher.userdata.errors import (
    IncorrectSizeError,
    InvalidAsciiError,
    InvalidFieldError,
    SignatureNotFoundError,
)


def test_parse_golden_fixture(ble_valid_blob: bytes) -> None:
    data = ble.parse(ble_valid_blob)
    assert data.serial == "TESTSN123"


def test_incorrect_size_rejected(ble_valid_blob: bytes) -> None:
    with pytest.raises(IncorrectSizeError):
        ble.parse(ble_valid_blob[:-1])
    with pytest.raises(IncorrectSizeError):
        ble.parse(ble_valid_blob + b"\x00")


def test_signature_not_found_never_defaults_to_offset_zero(ble_valid_blob: bytes) -> None:
    corrupted = bytearray(ble_valid_blob)
    corrupted[0] = 0x00
    with pytest.raises(SignatureNotFoundError):
        ble.parse(bytes(corrupted))


def test_invalid_ascii_serial_rejected(ble_valid_blob: bytes) -> None:
    corrupted = bytearray(ble_valid_blob)
    corrupted[8] = 0xFF
    with pytest.raises(InvalidAsciiError):
        ble.parse(bytes(corrupted))


def test_serialize_round_trip() -> None:
    blob = ble.serialize("ABC123")
    assert ble.parse(blob).serial == "ABC123"


def test_serialize_max_length_boundary() -> None:
    serial = "A" * ble.SN_MAX_LENGTH
    blob = ble.serialize(serial)
    assert ble.parse(blob).serial == serial


def test_serialize_rejects_too_long_serial() -> None:
    with pytest.raises(InvalidFieldError):
        ble.serialize("A" * (ble.SN_MAX_LENGTH + 1))


def test_serialize_rejects_empty_serial() -> None:
    with pytest.raises(InvalidFieldError):
        ble.serialize("")


def test_serialize_preserves_base_bytes_outside_known_fields() -> None:
    base = bytearray(ble.create_blank())
    base[5] = 0xAB  # a byte outside the magic (0-1) and serial (8-20) fields
    updated = ble.serialize("X", base=bytes(base))
    assert updated[5] == 0xAB


def test_serialize_rejects_wrong_size_base() -> None:
    with pytest.raises(IncorrectSizeError):
        ble.serialize("X", base=b"\x00" * 5)


def test_create_blank_has_magic_and_correct_size() -> None:
    blank = ble.create_blank()
    assert len(blank) == ble.USERDATA_LENGTH
    assert blank[:2] == ble.MAGIC
