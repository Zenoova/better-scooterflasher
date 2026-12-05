"""Shared enumerations used across the domain and registry layers."""

from __future__ import annotations

from enum import StrEnum


class SupportStatus(StrEnum):
    """How much evidence backs a claimed capability or profile.

    TESTED requires automated coverage and, for hardware-dependent claims,
    documented hardware-in-the-loop evidence. Nothing may be marked TESTED
    without both.
    """

    TESTED = "tested"
    EXPERIMENTAL = "experimental"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class RegionKind(StrEnum):
    MBR = "mbr"
    BOOTLOADER = "bootloader"
    FIRMWARE = "firmware"
    SOFTDEVICE = "softdevice"
    USERDATA = "userdata"
    UICR = "uicr"
    RESERVED = "reserved"
    OTHER = "other"


class Capability(StrEnum):
    PROBE = "probe"
    BACKUP = "backup"
    ERASE = "erase"
    FLASH_FIRMWARE = "flash_firmware"
    FLASH_BOOTLOADER = "flash_bootloader"
    FLASH_SOFTDEVICE = "flash_softdevice"
    USERDATA_READ = "userdata_read"
    USERDATA_EDIT = "userdata_edit"
    SERIAL_NUMBER_CHANGE = "serial_number_change"
    ACTIVATION_STATE_CHANGE = "activation_state_change"
    MILEAGE_CHANGE = "mileage_change"
    UNLOCK_READ_PROTECTION = "unlock_read_protection"
    BLE_UNLOCK = "ble_unlock"
    RESTORE = "restore"


class FirmwareKind(StrEnum):
    """Which board/subsystem a cataloged firmware file is for.

    DRV is the original's own term for the ESC/motor-controller board (its
    bootloader files are literally named ``mi_DRV.bin``/``nb_DRV.bin``);
    BLE is the dashboard board. BMS (battery management system) is
    cataloged for completeness but has no corresponding registry target
    yet — see docs/firmware-catalogs.md.
    """

    DRV = "drv"
    BLE = "ble"
    BMS = "bms"


class AdapterKind(StrEnum):
    AUTO = "auto"
    STLINK = "stlink"
    CMSIS_DAP = "cmsis-dap"
    JLINK = "jlink"
    RASPBERRY_PI_GPIO = "raspberrypi-gpio"
    CUSTOM = "custom"


class OperationStage(StrEnum):
    """Stages of the flash operation state machine, in nominal order."""

    DISCOVER = "discover"
    IDENTIFY = "identify"
    VALIDATE = "validate"
    BACKUP = "backup"
    PLAN = "plan"
    CONFIRM = "confirm"
    UNLOCK = "unlock"
    ERASE = "erase"
    WRITE = "write"
    VERIFY = "verify"
    RESTORE_USER_DATA = "restore_user_data"
    RESET = "reset"
    REPORT = "report"


class OperationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
