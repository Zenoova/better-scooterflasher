from __future__ import annotations

import pytest

from scooterflasher.userdata import esc
from scooterflasher.userdata.errors import (
    DuplicateSignatureError,
    IncorrectSizeError,
    InvalidAsciiError,
    InvalidFieldError,
    SignatureNotFoundError,
    TruncatedDataError,
)


def test_parse_golden_xiaomi_v1_fixture(esc_xiaomi_v1_blob: bytes) -> None:
    data = esc.parse(esc_xiaomi_v1_blob, sn_offset=esc.SN_OFFSET_DEFAULT, sn_length=14)
    assert data.serial == "16133/00000000"
    assert data.mileage_km == pytest.approx(12345.678)
    assert data.activated is True
    assert data.uid == bytes(range(12))


def test_parse_golden_xiaomi_v2_fixture(esc_xiaomi_v2_blob: bytes) -> None:
    data = esc.parse(esc_xiaomi_v2_blob, sn_offset=esc.SN_OFFSET_XIAOMI_V2, sn_length=20)
    assert data.serial == "49316/CHAL0000000001"
    assert data.mileage_km == 0.0
    assert data.activated is False


def test_incorrect_size_is_rejected(esc_xiaomi_v1_blob: bytes) -> None:
    with pytest.raises(IncorrectSizeError):
        esc.parse(esc_xiaomi_v1_blob[:-1], sn_offset=32, sn_length=14)
    with pytest.raises(IncorrectSizeError):
        esc.parse(esc_xiaomi_v1_blob + b"\x00", sn_offset=32, sn_length=14)


def test_signature_not_found_is_rejected(esc_xiaomi_v1_blob: bytes) -> None:
    corrupted = bytearray(esc_xiaomi_v1_blob)
    corrupted[0] = 0x00
    with pytest.raises(SignatureNotFoundError):
        esc.parse(bytes(corrupted), sn_offset=32, sn_length=14)


def test_truncated_serial_field_is_rejected(esc_xiaomi_v1_blob: bytes) -> None:
    # sn_offset + sn_length runs past the end of the (correctly sized) blob.
    with pytest.raises(TruncatedDataError):
        esc.parse(esc_xiaomi_v1_blob, sn_offset=1020, sn_length=14)


def test_invalid_ascii_serial_is_rejected(esc_xiaomi_v1_blob: bytes) -> None:
    corrupted = bytearray(esc_xiaomi_v1_blob)
    corrupted[32] = 0xFF  # not valid ASCII
    with pytest.raises(InvalidAsciiError):
        esc.parse(bytes(corrupted), sn_offset=32, sn_length=14)


def test_blank_blob_has_zero_filled_uid() -> None:
    # USERDATA_LENGTH (1023) always covers the UID field's [436, 448) range,
    # so a fixed-size blob with no UID written yet reads back as all-zero
    # bytes rather than None.
    blank = esc.create_blank()
    data = esc.parse(blank, sn_offset=32, sn_length=14)
    assert data.uid == bytes(12)


def test_find_signature_locates_magic_in_larger_buffer() -> None:
    buffer = b"\x00" * 100 + esc.MAGIC + b"\x00" * 50
    assert esc.find_signature(buffer) == 100


def test_find_signature_not_found_never_defaults_to_offset_zero() -> None:
    buffer = b"\x00" * 200
    with pytest.raises(SignatureNotFoundError):
        esc.find_signature(buffer)


def test_find_signature_duplicate_is_rejected() -> None:
    buffer = esc.MAGIC + b"\x00" * 50 + esc.MAGIC + b"\x00" * 50
    with pytest.raises(DuplicateSignatureError):
        esc.find_signature(buffer)


def test_serialize_preserves_unknown_bytes(esc_xiaomi_v1_blob: bytes) -> None:
    updated = esc.serialize(esc_xiaomi_v1_blob, sn_offset=32, sn_length=14, mileage_km=99.0)
    # Byte 500 is untouched by any known field; must be preserved exactly.
    assert updated[500] == esc_xiaomi_v1_blob[500]
    assert updated[:4] == esc.MAGIC  # magic untouched
    # Serial (a field we did NOT ask to change) must also be preserved.
    assert updated[32:46] == esc_xiaomi_v1_blob[32:46]


def test_serialize_round_trips_all_fields(esc_xiaomi_v1_blob: bytes) -> None:
    updated = esc.serialize(
        esc_xiaomi_v1_blob,
        sn_offset=32,
        sn_length=14,
        serial="99999/11111111",
        mileage_km=42.5,
        activated=False,
        uid=b"\xaa" * 12,
    )
    data = esc.parse(updated, sn_offset=32, sn_length=14)
    assert data.serial == "99999/11111111"
    assert data.mileage_km == pytest.approx(42.5)
    assert data.activated is False
    assert data.uid == b"\xaa" * 12


def test_serialize_rejects_wrong_length_uid(esc_xiaomi_v1_blob: bytes) -> None:
    with pytest.raises(InvalidFieldError):
        esc.serialize(esc_xiaomi_v1_blob, sn_offset=32, sn_length=14, uid=b"\xaa" * 11)


def test_serialize_rejects_serial_longer_than_field(esc_xiaomi_v1_blob: bytes) -> None:
    with pytest.raises(InvalidFieldError):
        esc.serialize(
            esc_xiaomi_v1_blob, sn_offset=32, sn_length=14, serial="way-too-long-for-14-bytes"
        )


def test_serialize_rejects_wrong_size_base() -> None:
    with pytest.raises(IncorrectSizeError):
        esc.serialize(b"\x00" * 10, sn_offset=32, sn_length=14, serial="x")


def test_serialize_rejects_negative_mileage(esc_xiaomi_v1_blob: bytes) -> None:
    with pytest.raises(InvalidFieldError):
        esc.serialize(esc_xiaomi_v1_blob, sn_offset=32, sn_length=14, mileage_km=-1.0)


def test_serialize_rejects_mileage_over_30000km(esc_xiaomi_v1_blob: bytes) -> None:
    # Matches the original's own sanity bound (core.py: "Mileage must be between 0
    # and 30000km") rather than only the raw uint32-milliseconds overflow.
    with pytest.raises(InvalidFieldError):
        esc.serialize(esc_xiaomi_v1_blob, sn_offset=32, sn_length=14, mileage_km=30000.1)


def test_serialize_accepts_mileage_at_the_30000km_boundary(esc_xiaomi_v1_blob: bytes) -> None:
    updated = esc.serialize(esc_xiaomi_v1_blob, sn_offset=32, sn_length=14, mileage_km=30000.0)
    data = esc.parse(updated, sn_offset=32, sn_length=14)
    assert data.mileage_km == pytest.approx(30000.0)


def test_create_blank_has_magic_and_is_correct_size() -> None:
    blank = esc.create_blank()
    assert len(blank) == esc.USERDATA_LENGTH
    assert blank[:4] == esc.MAGIC
