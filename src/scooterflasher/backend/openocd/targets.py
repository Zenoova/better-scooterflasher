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

# MCU families known to ship with pin/register/flash-driver-compatible
# clone silicon (GD32, AT32, and others sold as STM32F1-family
# replacements) that answers the SWD/JTAG CPU identification query with a
# different (or no) tap ID than a genuine part - the only thing that
# actually differs for flashing purposes, since OpenOCD's stm32f1x flash
# driver otherwise works against them unmodified. A family absent here has
# no known clone-chip variant to bypass identification for.
_CLONE_CHIP_FAMILIES = {"STM32F1"}


def target_config_commands(mcu_family: str, *, allow_clone_chip: bool = False) -> list[str]:
    cfg = _STOCK_TARGET_CFG.get(mcu_family)
    if cfg is None:
        raise UnsupportedCombinationError(
            f"no OpenOCD target script mapping for MCU family {mcu_family!r}"
        )
    if not allow_clone_chip:
        return ["-f", cfg]
    if mcu_family not in _CLONE_CHIP_FAMILIES:
        raise UnsupportedCombinationError(
            f"no known clone-chip variant to bypass identification for MCU family {mcu_family!r}"
        )
    # OpenOCD's stock target scripts read a pre-set CPUTAPID Tcl variable
    # before falling back to the genuine part's expected id; 0 is the
    # documented wildcard that accepts any tap id instead of rejecting a
    # clone's different one. Setting it via -c before -f (rather than
    # bundling a modified copy of the stock script the way the original did with
    # stm32f1x-nocpuid.cfg/at32.cfg) covers every STM32F1-compatible clone
    # uniformly, not just the two the original happened to special-case.
    # UNVERIFIED AGAINST REAL HARDWARE - see backend.py's module docstring.
    return ["-c", "set CPUTAPID 0", "-f", cfg]


def unlock_command(mcu_family: str) -> str:
    command = _UNLOCK_COMMANDS.get(mcu_family)
    if command is None:
        raise UnsupportedCombinationError(
            f"no unlock command mapping for MCU family {mcu_family!r}"
        )
    return command
