"""BLE dashboard (nRF51) user-data codec.

23-byte blob, magic ``0x55AA`` at offset 0, an ASCII display-name/serial
string (1-13 chars, null-padded) at offset 8. Confirmed by the audit
against the original ScooterFlasher's ``core.py`` BLE userdata generation.
"""

from __future__ import annotations

from dataclasses import dataclass

from scooterflasher.userdata.errors import (
    IncorrectSizeError,
    InvalidAsciiError,
    InvalidFieldError,
    SignatureNotFoundError,
)

USERDATA_LENGTH = 23
MAGIC = bytes([0x55, 0xAA])
SN_OFFSET = 8
SN_MAX_LENGTH = 13


@dataclass(frozen=True)
class BleUserData:
    serial: str


def parse(blob: bytes) -> BleUserData:
    if len(blob) != USERDATA_LENGTH:
        raise IncorrectSizeError(
            f"BLE userdata must be exactly {USERDATA_LENGTH} bytes, got {len(blob)}"
        )
    if blob[:2] != MAGIC:
        raise SignatureNotFoundError(
            f"expected magic {MAGIC.hex()} at offset 0, got {blob[:2].hex()}"
        )

    raw = blob[SN_OFFSET : SN_OFFSET + SN_MAX_LENGTH]
    try:
        serial = raw.rstrip(b"\x00").decode("ascii")
    except UnicodeDecodeError as exc:
        raise InvalidAsciiError(f"serial field is not valid ASCII: {raw!r}") from exc
    return BleUserData(serial=serial)


def create_blank() -> bytes:
    buf = bytearray(USERDATA_LENGTH)
    buf[:2] = MAGIC
    return bytes(buf)


def serialize(serial: str, *, base: bytes | None = None) -> bytes:
    if not (1 <= len(serial) <= SN_MAX_LENGTH):
        raise InvalidFieldError(
            f"serial {serial!r} must be between 1 and {SN_MAX_LENGTH} characters"
        )
    try:
        encoded = serial.encode("ascii")
    except UnicodeEncodeError as exc:
        raise InvalidFieldError(f"serial {serial!r} is not ASCII") from exc

    if base is not None:
        if len(base) != USERDATA_LENGTH:
            raise IncorrectSizeError(
                f"BLE userdata must be exactly {USERDATA_LENGTH} bytes, got {len(base)}"
            )
        buf = bytearray(base)
    else:
        buf = bytearray(USERDATA_LENGTH)

    buf[:2] = MAGIC
    buf[SN_OFFSET : SN_OFFSET + SN_MAX_LENGTH] = encoded.ljust(SN_MAX_LENGTH, b"\x00")
    return bytes(buf)
