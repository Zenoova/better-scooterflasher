from __future__ import annotations

import pytest

from scooterflasher.backend.errors import UnsupportedCombinationError
from scooterflasher.backend.openocd.targets import target_config_commands, unlock_command


def test_nrf51_target_config() -> None:
    assert target_config_commands("nRF51") == ["-f", "target/nrf51.cfg"]


def test_stm32f1_target_config() -> None:
    assert target_config_commands("STM32F1") == ["-f", "target/stm32f1x.cfg"]


def test_unknown_family_target_config_fails_closed() -> None:
    with pytest.raises(UnsupportedCombinationError):
        target_config_commands("SomeUnknownFamily")


def test_unlock_commands() -> None:
    assert unlock_command("nRF51") == "nrf51 mass_erase 0"
    assert unlock_command("STM32F1") == "stm32f1x unlock 0"


def test_unknown_family_unlock_fails_closed() -> None:
    with pytest.raises(UnsupportedCombinationError):
        unlock_command("SomeUnknownFamily")
