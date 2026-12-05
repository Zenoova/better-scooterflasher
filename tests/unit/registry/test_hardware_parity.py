"""Behavioral parity layer against better-scooterflasher-fork and the original's
ground-truth flash memory maps.

Every constant below is cited to an exact source line, re-derived
directly rather than trusted from prior notes. Two source generations
matter for the BLE (nRF51) map specifically:

- ``master`` (== better-scooterflasher-fork's checked-out branch, base
  commit ``fd0de0f``): ``flash_nrf51`` hardcodes the bootloader at
  ``0x000000`` for every device - a bug ("colliding with reasonable
  layouts near the top of a 256KB part", per docs/migration-from-scooterflasher.md).
- ``origin/pyqt6@6db108e`` ("Fix flashing BLE (thx @BastelPichi)"): a
  real, unmerged commit on the original's own GitHub remote (verified via
  ``git log --all``/``git show`` in the reference clone - not present on
  ``master`` *or* on the fork, which branched from ``master`` before this
  fix existed) that corrects the bootloader address and one of the two
  userdata addresses. This is the authoritative fix; Better ScooterFlasher's registry
  already carries it. See docs/migration-from-scooterflasher.md for the full account
  and git-branch detail so a future contributor doesn't have to
  re-discover this by reading the fork's stale checked-out branch, which
  is exactly what a first pass at this audit did (see CHANGELOG).

ESC (STM32F1-family) addresses are unaffected by ``6db108e`` (that commit
only touches ``flash_nrf51``/BLE) and were already an exact match on
first read.

Every loaded profile is checked against these constants individually and
via a completeness sweep that fails closed if a future profile isn't
classified into a known hardware-layout family - nothing here derives an
address from a neighboring region's size.
"""

from __future__ import annotations

import pytest

from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.registry.loader import DeviceRegistry

# --------------------------------------------------------------------------
# ESC (STM32F1-family) memory map. core.py:53-64 (flash_stm32): bootloader
# at bank base, firmware at a fixed +0x1000, userdata at a brand-dependent
# fixed offset. Unaffected by the pyqt6 BLE fix.
#
# core.py passes those numbers to OpenOCD's `flash write_bank 0 <file>
# [offset]`, so they are offsets into the flash bank, not addresses. The
# bank starts at 0x08000000 (`flash bank ... stm32f1x 0x08000000` in the original's
# target scripts). Better ScooterFlasher's registry and backend use absolute addresses.
# --------------------------------------------------------------------------

ESC_FLASH_BASE = 0x08000000
ESC_BOOTLOADER_START = ESC_FLASH_BASE
ESC_FIRMWARE_START = ESC_FLASH_BASE + 0x1000  # core.py:56

# core.py:44-46: XIAOMI_DEV -> brand "mi"; NINEBOT_DEV+XIAOMI_V2_DEV -> "nb".
# core.py:58-61: userdata offset depends on that same brand grouping.
ESC_USERDATA_START_XIAOMI_V1 = ESC_FLASH_BASE + 0xF800  # core.py:61 (self.device in XIAOMI_DEV)
ESC_USERDATA_START_NINEBOT_AND_XIAOMI_V2 = ESC_FLASH_BASE + 0x1C000  # core.py:59

# utils.py XIAOMI_DEV = ["m365","pro","pro2","1s","lite","mi3"]; everything
# else (Ninebot + Xiaomi "V2" 4pro family) uses the other offset.
ESC_XIAOMI_V1_MODELS = frozenset(
    {
        "xiaomi-m365",
        "xiaomi-m365-pro",
        "xiaomi-pro-2",
        "xiaomi-1s",
        "xiaomi-essential",
        "xiaomi-mi3",
    }
)
ESC_NINEBOT_OR_XIAOMI_V2_MODELS = frozenset(
    {
        "ninebot-max",
        "ninebot-es4x",
        "ninebot-esx-e",
        "ninebot-f-series",
        "ninebot-f2",
        "ninebot-f2-plus",
        "ninebot-f2-pro",
        "ninebot-g2",
        "ninebot-t15",
        "xiaomi-4-pro",
        "xiaomi-4-pro-plus",
        "xiaomi-4-pro-max",
    }
)

# --------------------------------------------------------------------------
# BLE (nRF51-family) memory map, per origin/pyqt6@6db108e (the corrected,
# authoritative version - see module docstring). UICR is always
# 0x10001000, a separate physical region from main flash.
# --------------------------------------------------------------------------

BLE_UICR_START = 0x10001000
BLE_UICR_LENGTH = 1024

BLE_LEGACY_BOOTLOADER_START = 0x3C000
BLE_LEGACY_FIRMWARE_START = 0x18000
BLE_LEGACY_USERDATA_START = 0x3B400

BLE_PREFIX_BOOTLOADER_START = 0x3D000
BLE_PREFIX_FIRMWARE_START = 0x1B000
BLE_PREFIX_USERDATA_START = 0x3B800

# utils.py V2_BLE_PREFIX = ["pro2", "1s", "lite", "mi3"].
BLE_PREFIX_MODELS = frozenset({"xiaomi-pro-2", "xiaomi-1s", "xiaomi-essential", "xiaomi-mi3"})
BLE_LEGACY_MODELS = frozenset(
    {
        "xiaomi-m365",
        "xiaomi-m365-pro",
        "ninebot-max",
        "ninebot-es4x",
        "ninebot-esx-e",
        "ninebot-f-series",
        "ninebot-t15",
    }
)

# 6db108e widens the BLE-unsupported list from just ["g2"] to
# ["g2","f2","f2plus","f2pro"] + XIAOMI_V2_DEV (utils.py diff); Better ScooterFlasher's
# registry already reflects this exact list.
BLE_UNSUPPORTED_MODELS = frozenset(
    {
        "ninebot-g2",
        "ninebot-f2",
        "ninebot-f2-plus",
        "ninebot-f2-pro",
        "xiaomi-4-pro",
        "xiaomi-4-pro-plus",
        "xiaomi-4-pro-max",
    }
)


def _registry() -> DeviceRegistry:
    return DeviceRegistry.load_builtin()


def _esc_target(profile: ScooterProfile) -> Target:
    return next(t for t in profile.targets if t.id.endswith("-esc"))


def _ble_target(profile: ScooterProfile) -> Target | None:
    return next((t for t in profile.targets if t.id.endswith("-ble")), None)


# --------------------------------------------------------------------------
# Registry completeness: every profile must be classified. A new profile
# that isn't added to one of the sets above fails loudly here instead of
# silently inheriting whatever address its author happened to type in.
# --------------------------------------------------------------------------


def test_every_esc_capable_profile_is_classified_into_a_known_brand_group() -> None:
    known = ESC_XIAOMI_V1_MODELS | ESC_NINEBOT_OR_XIAOMI_V2_MODELS
    for profile in _registry():
        assert profile.model_id in known, (
            f"{profile.model_id!r} has an ESC target but is not classified into "
            "ESC_XIAOMI_V1_MODELS or ESC_NINEBOT_OR_XIAOMI_V2_MODELS in "
            "test_hardware_parity.py - classify it before trusting its userdata offset"
        )
    assert not (ESC_XIAOMI_V1_MODELS & ESC_NINEBOT_OR_XIAOMI_V2_MODELS)


def test_every_ble_capable_profile_is_classified_into_a_known_layout_family() -> None:
    registry = _registry()
    known = BLE_LEGACY_MODELS | BLE_PREFIX_MODELS | BLE_UNSUPPORTED_MODELS
    for profile in registry:
        assert profile.model_id in known, (
            f"{profile.model_id!r} is not classified in test_hardware_parity.py - "
            "add it to BLE_LEGACY_MODELS, BLE_PREFIX_MODELS, or BLE_UNSUPPORTED_MODELS "
            "before trusting its BLE region addresses"
        )
        has_ble_target = _ble_target(profile) is not None
        if profile.model_id in BLE_UNSUPPORTED_MODELS:
            assert not has_ble_target, profile.model_id
        else:
            assert has_ble_target, profile.model_id
    assert not (BLE_LEGACY_MODELS & BLE_PREFIX_MODELS)
    assert not ((BLE_LEGACY_MODELS | BLE_PREFIX_MODELS) & BLE_UNSUPPORTED_MODELS)


# --------------------------------------------------------------------------
# ESC: exact addresses, every profile, parameterized over the live registry.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("model_id", sorted(ESC_XIAOMI_V1_MODELS))
def test_esc_xiaomi_v1_userdata_offset(model_id: str) -> None:
    esc = _esc_target(_registry().get(model_id))
    assert esc.region("bootloader").start == ESC_BOOTLOADER_START
    assert esc.region("firmware").start == ESC_FIRMWARE_START
    assert esc.region("userdata").start == ESC_USERDATA_START_XIAOMI_V1


@pytest.mark.parametrize("model_id", sorted(ESC_NINEBOT_OR_XIAOMI_V2_MODELS))
def test_esc_ninebot_or_xiaomi_v2_userdata_offset(model_id: str) -> None:
    esc = _esc_target(_registry().get(model_id))
    assert esc.region("bootloader").start == ESC_BOOTLOADER_START
    assert esc.region("firmware").start == ESC_FIRMWARE_START
    assert esc.region("userdata").start == ESC_USERDATA_START_NINEBOT_AND_XIAOMI_V2


# --------------------------------------------------------------------------
# BLE: exact addresses, every profile, parameterized.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("model_id", sorted(BLE_LEGACY_MODELS))
def test_ble_legacy_layout(model_id: str) -> None:
    ble = _ble_target(_registry().get(model_id))
    assert ble is not None
    assert ble.region("bootloader").start == BLE_LEGACY_BOOTLOADER_START
    assert ble.region("firmware").start == BLE_LEGACY_FIRMWARE_START
    assert ble.region("userdata").start == BLE_LEGACY_USERDATA_START
    assert ble.region("uicr").start == BLE_UICR_START
    assert ble.region("uicr").length == BLE_UICR_LENGTH


@pytest.mark.parametrize("model_id", sorted(BLE_PREFIX_MODELS))
def test_ble_prefix_layout(model_id: str) -> None:
    ble = _ble_target(_registry().get(model_id))
    assert ble is not None
    assert ble.region("bootloader").start == BLE_PREFIX_BOOTLOADER_START
    assert ble.region("firmware").start == BLE_PREFIX_FIRMWARE_START
    assert ble.region("userdata").start == BLE_PREFIX_USERDATA_START
    assert ble.region("uicr").start == BLE_UICR_START
    assert ble.region("uicr").length == BLE_UICR_LENGTH


def test_ble_uicr_is_always_the_same_fixed_address() -> None:
    for model_id in BLE_LEGACY_MODELS | BLE_PREFIX_MODELS:
        ble = _ble_target(_registry().get(model_id))
        assert ble is not None
        assert ble.region("uicr").start == BLE_UICR_START
        assert ble.region("uicr").length == BLE_UICR_LENGTH


def test_ble_bootloader_sits_above_userdata_in_both_families() -> None:
    # The corrected (pyqt6) layout puts the bootloader/SoftDevice near the
    # top of the 256KB part, above userdata - the opposite of a naive
    # "regions packed contiguously from the bottom" assumption. Pin that
    # ordering explicitly so nobody "simplifies" it back to a contiguous
    # layout.
    for model_id in BLE_LEGACY_MODELS | BLE_PREFIX_MODELS:
        ble = _ble_target(_registry().get(model_id))
        assert ble is not None
        assert ble.region("firmware").start < ble.region("userdata").start
        assert ble.region("userdata").start < ble.region("bootloader").start


def test_no_ble_main_flash_region_overlaps_another_within_the_same_target() -> None:
    for model_id in BLE_LEGACY_MODELS | BLE_PREFIX_MODELS:
        ble = _ble_target(_registry().get(model_id))
        assert ble is not None
        # UICR lives in a separate physical address space from main flash
        # (0x10001000 vs a 256KB window starting at 0), so it's excluded
        # from the contiguous-overlap check below by construction.
        main_flash = [r for r in ble.regions if r.name != "uicr"]
        spans = sorted((r.start, r.start + r.length, r.name) for r in main_flash)
        for (_, end, name), (next_start, _, next_name) in zip(spans, spans[1:], strict=False):
            assert end <= next_start, (
                f"{model_id}: region {name!r} [ends at {end:#x}] overlaps "
                f"{next_name!r} [starts at {next_start:#x}]"
            )
