from __future__ import annotations

import pytest

from scooterflasher.domain.enums import RegionKind
from scooterflasher.domain.models import MCUVariant, MemoryRegion, Target


@pytest.fixture
def target() -> Target:
    return Target(
        id="fake-target",
        mcu=MCUVariant(
            name="FakeMCU",
            family="Fake",
            core="Cortex-M0",
            flash_size_bytes=65536,
            ram_size_bytes=8192,
            page_size_bytes=1024,
        ),
        regions=(
            MemoryRegion(name="bootloader", kind=RegionKind.BOOTLOADER, start=0, length=4096),
            MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=4096, length=8192),
            MemoryRegion(name="userdata", kind=RegionKind.USERDATA, start=12288, length=1024),
        ),
    )
