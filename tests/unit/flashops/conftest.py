from __future__ import annotations

import pytest

from scooterflasher.domain.enums import RegionKind, SupportStatus
from scooterflasher.domain.models import (
    ArtifactConstraint,
    MCUVariant,
    MemoryRegion,
    ScooterProfile,
    Target,
)


@pytest.fixture
def target() -> Target:
    return Target(
        id="test-esc",
        mcu=MCUVariant(
            name="TestMCU",
            family="Test",
            core="Cortex-M3",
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


@pytest.fixture
def profile(target: Target) -> ScooterProfile:
    return ScooterProfile(
        model_id="test-model",
        display_name="Test Model",
        manufacturer="Test",
        targets=(target,),
        support_status=SupportStatus.EXPERIMENTAL,
        artifact_constraints=(
            ArtifactConstraint(target_id=target.id, region_name="firmware", max_size_bytes=4096),
        ),
    )
