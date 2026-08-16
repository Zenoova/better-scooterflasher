"""Map a domain MCU family onto stock OpenOCD target scripts and the
chip-specific commands that have no generic equivalent (unlock, mass erase).

Deliberately small and explicit: an unknown family fails closed rather than
guessing a plausible-looking command for hardware nobody has verified it
against.
"""

from __future__ import annotations

from scooterflasher.backend.errors import UnsupportedCombinationError

# Stock target scripts shipped with any standard OpenOCD install.
_STOCK_TARGET_CFG = {
    "nRF51": "target/nrf51.cfg",
    "STM32F1": "target/stm32f1x.cfg",
}

# nRF51's APPROTECT read-protection and STM32F1's RDP are both cleared by a
# mass erase; there is no separate "unlock" step distinct from erasing.
_UNLOCK_COMMANDS = {
    "nRF51": "nrf51 mass_erase 0",
    "STM32F1": "stm32f1x unlock 0",
}


def target_config_commands(mcu_family: str) -> list[str]:
    cfg = _STOCK_TARGET_CFG.get(mcu_family)
    if cfg is None:
        raise UnsupportedCombinationError(
            f"no OpenOCD target script mapping for MCU family {mcu_family!r}"
        )
    return ["-f", cfg]


def unlock_command(mcu_family: str) -> str:
    command = _UNLOCK_COMMANDS.get(mcu_family)
    if command is None:
        raise UnsupportedCombinationError(
            f"no unlock command mapping for MCU family {mcu_family!r}"
        )
    return command
