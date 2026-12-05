"""ESC (motor controller) user-data codec.

Layout reverse-engineered from the original ScooterFlasher (``core.py``:
``generate_userdata_esc`` / ``parse_userdata_esc_ram``), confirmed by the
Audit (see docs/migration-from-scooterflasher.md):

- 1023-byte blob, magic ``5C 51 EE 07`` at offset 0.
- Serial number: ASCII, at byte offset 168 for the Xiaomi V2 family
  (4pro/4proplus/4promax), offset 32 for every other model.
- Mileage: 4 bytes, little-endian, milliseconds, at offset 82.
- Activation flag: 1 byte at offset 59, value 8 means activated.
- UID: 12 bytes at offset 436; meaningful once the ESC has reported its
  UID (e.g. after ``--extract-uid``), all-zero otherwise.

The activation-status readback the original took from a *full RAM dump* used a
different offset (58:60, big-endian) — that is a different, larger data
structure (the whole RAM image, not the persisted userdata blob) and is
not modeled here; see the module docstring caveat in
docs/migration-from-scooterflasher.md before assuming the two are interchangeable.
"""

from __future__ import annotations

from dataclasses import dataclass

from scooterflasher.userdata.errors import (
    DuplicateSignatureError,
    IncorrectSizeError,
    InvalidAsciiError,
    InvalidFieldError,
    SignatureNotFoundError,
    TruncatedDataError,
)

USERDATA_LENGTH = 1023
MAGIC = bytes.fromhex("5C51EE07")

SN_OFFSET_DEFAULT = 32
SN_OFFSET_XIAOMI_V2 = 168
MILEAGE_OFFSET = 82
MILEAGE_LENGTH = 4
ACTIVATION_OFFSET = 59
ACTIVATION_VALUE = 8
UID_OFFSET = 436
UID_LENGTH = 12

# The original's flash_esc() rejected anything outside this range as an obvious typo
# before ever touching hardware (core.py: "Mileage must be between 0 and
# 30000km"); kept as a sanity bound here rather than only the raw
# uint32-milliseconds overflow check below.
MAX_MILEAGE_KM = 30000


@dataclass(frozen=True)
class EscUserData:
    serial: str
    mileage_km: float
    activated: bool
    uid: bytes


def find_signature(buffer: bytes, *, magic: bytes = MAGIC) -> int:
    """Locate ``magic`` in an arbitrary buffer (e.g. a RAM dump).

    Raises SignatureNotFoundError if absent and DuplicateSignatureError if
    it appears more than once — offset 0 is never assumed as a fallback.
    """
    positions = [
        i for i in range(len(buffer) - len(magic) + 1) if buffer[i : i + len(magic)] == magic
    ]
    if not positions:
        raise SignatureNotFoundError(f"magic {magic.hex()} not found in {len(buffer)}-byte buffer")
    if len(positions) > 1:
        raise DuplicateSignatureError(
            f"magic {magic.hex()} found at {len(positions)} offsets {positions}; "
            "ambiguous userdata location"
        )
    return positions[0]


def _require_size(blob: bytes) -> None:
    if len(blob) != USERDATA_LENGTH:
        raise IncorrectSizeError(
            f"ESC userdata must be exactly {USERDATA_LENGTH} bytes, got {len(blob)}"
        )


def parse(blob: bytes, *, sn_offset: int, sn_length: int) -> EscUserData:
    _require_size(blob)
    if blob[: len(MAGIC)] != MAGIC:
        raise SignatureNotFoundError(
            f"expected magic {MAGIC.hex()} at offset 0, got {blob[: len(MAGIC)].hex()}"
        )

    sn_end = sn_offset + sn_length
    if sn_end > len(blob):
        raise TruncatedDataError(
            f"serial field [{sn_offset}, {sn_end}) exceeds {len(blob)}-byte blob"
        )
    raw_sn = blob[sn_offset:sn_end]
    try:
        serial = raw_sn.rstrip(b"\x00").decode("ascii")
    except UnicodeDecodeError as exc:
        raise InvalidAsciiError(f"serial field is not valid ASCII: {raw_sn!r}") from exc

    mileage_raw = blob[MILEAGE_OFFSET : MILEAGE_OFFSET + MILEAGE_LENGTH]
    mileage_ms = int.from_bytes(mileage_raw, "little")
    mileage_km = mileage_ms / 1000.0

    activated = blob[ACTIVATION_OFFSET] == ACTIVATION_VALUE

    # UID_OFFSET + UID_LENGTH (448) is always within USERDATA_LENGTH (1023),
    # which _require_size() above already enforced, so this field is always
    # present — just all-zero when no UID has been extracted yet.
    uid = blob[UID_OFFSET : UID_OFFSET + UID_LENGTH]

    return EscUserData(serial=serial, mileage_km=mileage_km, activated=activated, uid=uid)


def create_blank() -> bytes:
    """A fresh, zero-filled blob with only the magic set.

    Not a "verified factory default" — just a documented, deterministic
    starting point for serialize() to build on when no prior backup exists.
    """
    buf = bytearray(USERDATA_LENGTH)
    buf[: len(MAGIC)] = MAGIC
    return bytes(buf)


def serialize(
    base: bytes,
    *,
    sn_offset: int,
    sn_length: int,
    serial: str | None = None,
    mileage_km: float | None = None,
    activated: bool | None = None,
    uid: bytes | None = None,
) -> bytes:
    """Return a copy of ``base`` with the given fields updated.

    Every byte of ``base`` outside the fields being changed is preserved
    unchanged, including bytes this codec doesn't otherwise interpret.
    """
    _require_size(base)
    buf = bytearray(base)

    if serial is not None:
        try:
            encoded = serial.encode("ascii")
        except UnicodeEncodeError as exc:
            raise InvalidFieldError(f"serial {serial!r} is not ASCII") from exc
        if len(encoded) > sn_length:
            raise InvalidFieldError(
                f"serial {serial!r} is {len(encoded)} bytes, exceeds {sn_length}-byte field"
            )
        buf[sn_offset : sn_offset + sn_length] = encoded.ljust(sn_length, b"\x00")

    if mileage_km is not None:
        if mileage_km < 0 or mileage_km > MAX_MILEAGE_KM:
            raise InvalidFieldError(f"mileage_km must be between 0 and {MAX_MILEAGE_KM}")
        ms = round(mileage_km * 1000)
        if ms >= 2**32:
            raise InvalidFieldError(f"mileage_km {mileage_km} is out of range")
        buf[MILEAGE_OFFSET : MILEAGE_OFFSET + MILEAGE_LENGTH] = ms.to_bytes(
            MILEAGE_LENGTH, "little"
        )

    if activated is not None:
        buf[ACTIVATION_OFFSET] = ACTIVATION_VALUE if activated else 0

    if uid is not None:
        if len(uid) != UID_LENGTH:
            raise InvalidFieldError(f"uid must be exactly {UID_LENGTH} bytes, got {len(uid)}")
        buf[UID_OFFSET : UID_OFFSET + UID_LENGTH] = uid

    return bytes(buf)
