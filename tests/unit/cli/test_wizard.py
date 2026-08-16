"""Tests for the interactive wizard's orchestration logic.

InquirerPy prompts render to a real terminal, so they're mocked at the
`inquirer.<prompt_type>(...).execute()` boundary — the same kind of test
double this project already uses at hardware/network boundaries. What's
under test is the wizard's own logic: what choices it builds, what it does
with a picked value, and how it turns a sequence of answers into a
FlashOptions/AdapterConfig/etc.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scooterflasher.catalog.models import FirmwareVersionEntry, ModelFirmwareCatalog
from scooterflasher.cli import _wizard
from scooterflasher.domain.enums import AdapterKind, FirmwareKind, RegionKind, SupportStatus
from scooterflasher.domain.models import MCUVariant, MemoryRegion, Target
from scooterflasher.registry.loader import DeviceRegistry


def _mock_execute(return_value: object) -> MagicMock:
    prompt = MagicMock()
    prompt.execute.return_value = return_value
    return prompt


def test_is_interactive_true_when_both_streams_are_ttys(monkeypatch) -> None:
    monkeypatch.setattr(_wizard.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(_wizard.sys.stdout, "isatty", lambda: True)
    assert _wizard.is_interactive() is True


def test_is_interactive_false_when_not_a_tty(monkeypatch) -> None:
    monkeypatch.setattr(_wizard.sys.stdin, "isatty", lambda: False)
    assert _wizard.is_interactive() is False


def test_execute_wraps_keyboard_interrupt() -> None:
    prompt = MagicMock()
    prompt.execute.side_effect = KeyboardInterrupt
    with pytest.raises(_wizard.WizardCancelled):
        _wizard._execute(prompt)


def test_describe_confirmation_known_token() -> None:
    assert "whole target" in _wizard._describe_confirmation("mass_erase")


def test_describe_confirmation_experimental_profile_prefix() -> None:
    text = _wizard._describe_confirmation("experimental_profile:experimental")
    assert "experimental" in text


def test_describe_confirmation_unverified_artifact_prefix() -> None:
    text = _wizard._describe_confirmation("unverified_artifact:my-fw")
    assert "my-fw" in text


def test_describe_confirmation_unknown_token_falls_back_to_itself() -> None:
    assert _wizard._describe_confirmation("some_future_token") == "some_future_token"


def test_pick_device_fuzzy_searches_and_resolves(monkeypatch) -> None:
    registry = DeviceRegistry.load_builtin()
    with patch.object(
        _wizard.inquirer, "fuzzy", return_value=_mock_execute("xiaomi-m365")
    ) as fuzzy:
        profile = _wizard.pick_device(registry)
    assert profile.model_id == "xiaomi-m365"
    # Every registered profile should appear as a choice.
    choices = fuzzy.call_args.kwargs["choices"]
    assert len(choices) == len(registry)


def test_pick_target_auto_returns_single_target_without_prompting() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("ninebot-g2")  # single target
    with patch.object(_wizard.inquirer, "select") as select:
        target = _wizard.pick_target(profile)
    select.assert_not_called()
    assert target.id == "ninebot-g2-esc"


def test_pick_target_prompts_when_ambiguous() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("xiaomi-pro-2")  # esc + ble
    with patch.object(_wizard.inquirer, "select", return_value=_mock_execute("xiaomi-pro-2-ble")):
        target = _wizard.pick_target(profile)
    assert target.id == "xiaomi-pro-2-ble"


def test_pick_adapter_config_stlink_prompts_for_serial_and_clock() -> None:
    from scooterflasher.config.settings import Settings

    with (
        patch.object(_wizard.inquirer, "select", return_value=_mock_execute("stlink")),
        patch.object(
            _wizard.inquirer, "text", side_effect=[_mock_execute("ABC123"), _mock_execute("2000")]
        ),
    ):
        config = _wizard.pick_adapter_config(Settings())

    assert config.kind == AdapterKind.STLINK
    assert config.serial == "ABC123"
    assert config.clock_khz == 2000


def test_pick_adapter_config_raspberry_pi_gpio_prompts_for_pins() -> None:
    from scooterflasher.config.settings import Settings

    with (
        patch.object(_wizard.inquirer, "select", return_value=_mock_execute("raspberrypi-gpio")),
        patch.object(
            _wizard.inquirer,
            "number",
            side_effect=[_mock_execute(1), _mock_execute(5), _mock_execute(6)],
        ),
        patch.object(_wizard.inquirer, "confirm", return_value=_mock_execute(False)),
        patch.object(_wizard.inquirer, "text", return_value=_mock_execute("")),
    ):
        config = _wizard.pick_adapter_config(Settings())

    assert config.kind == AdapterKind.RASPBERRY_PI_GPIO
    assert config.gpio_chip == 1
    assert config.gpio_swdio == 5
    assert config.gpio_swclk == 6
    assert config.gpio_reset is None


def test_pick_bool_returns_answer() -> None:
    with patch.object(_wizard.inquirer, "confirm", return_value=_mock_execute(True)):
        assert _wizard.pick_bool("ok?") is True


def test_pick_optional_text_blank_is_none() -> None:
    with patch.object(_wizard.inquirer, "text", return_value=_mock_execute("   ")):
        assert _wizard.pick_optional_text("x?") is None


def test_pick_optional_text_returns_stripped_value() -> None:
    with patch.object(_wizard.inquirer, "text", return_value=_mock_execute("  hello  ")):
        assert _wizard.pick_optional_text("x?") == "hello"


def test_pick_optional_float_blank_is_none() -> None:
    with patch.object(_wizard.inquirer, "text", return_value=_mock_execute("")):
        assert _wizard.pick_optional_float("x?") is None


def test_pick_optional_float_invalid_raises_click_exception() -> None:
    import click

    with (
        patch.object(_wizard.inquirer, "text", return_value=_mock_execute("not-a-number")),
        pytest.raises(click.ClickException),
    ):
        _wizard.pick_optional_float("x?")


def test_pick_optional_bool_choice() -> None:
    with patch.object(_wizard.inquirer, "select", return_value=_mock_execute(True)):
        assert _wizard.pick_optional_bool_choice("activate?") is True


def test_pick_confirmations_only_includes_confirmed_tokens() -> None:
    with patch.object(
        _wizard.inquirer, "confirm", side_effect=[_mock_execute(True), _mock_execute(False)]
    ):
        result = _wizard.pick_confirmations(["mass_erase", "skip_backup"])
    assert result == frozenset({"mass_erase"})


def test_pick_backup_dir_lists_directories_newest_first(tmp_path: Path) -> None:
    (tmp_path / "20260101T000000Z-a-b").mkdir()
    (tmp_path / "20260601T000000Z-a-b").mkdir()
    chosen_dir = tmp_path / "20260601T000000Z-a-b"
    with patch.object(_wizard.inquirer, "fuzzy", return_value=_mock_execute(str(chosen_dir))):
        result = _wizard.pick_backup_dir(tmp_path)
    assert result == chosen_dir


def test_pick_backup_dir_raises_when_none_found(tmp_path: Path) -> None:
    import click

    with pytest.raises(click.ClickException):
        _wizard.pick_backup_dir(tmp_path / "does-not-exist")


def _target(target_id: str = "xiaomi-m365-esc", family: str = "Test") -> Target:
    return Target(
        id=target_id,
        mcu=MCUVariant(
            name="Test",
            family=family,
            core="Cortex-M0",
            flash_size_bytes=65536,
            ram_size_bytes=8192,
            page_size_bytes=1024,
        ),
        regions=(MemoryRegion(name="firmware", kind=RegionKind.FIRMWARE, start=0, length=4096),),
    )


def test_infer_firmware_kind_esc_is_drv() -> None:
    assert _wizard._infer_firmware_kind(_target("xiaomi-m365-esc")) == FirmwareKind.DRV


def test_infer_firmware_kind_ble_is_ble() -> None:
    assert _wizard._infer_firmware_kind(_target("xiaomi-m365-ble")) == FirmwareKind.BLE


def test_infer_firmware_kind_unknown_suffix_is_none() -> None:
    assert _wizard._infer_firmware_kind(_target("xiaomi-m365-bms")) is None


def test_pick_firmware_writes_skip_returns_empty(tmp_path: Path) -> None:
    catalog_service = MagicMock()
    with patch.object(_wizard.inquirer, "checkbox", return_value=_mock_execute([])):
        writes = _wizard.pick_firmware_writes(catalog_service, "xiaomi-m365", _target())
    assert writes == ()
    catalog_service.load_all.assert_not_called()


def test_pick_firmware_writes_local_file(tmp_path: Path) -> None:
    fw_path = tmp_path / "fw.bin"
    fw_path.write_bytes(b"\x01\x02\x03")
    catalog_service = MagicMock()
    catalog_service.load_all.return_value = {}

    with (
        patch.object(_wizard.inquirer, "checkbox", return_value=_mock_execute(["firmware"])),
        patch.object(_wizard.inquirer, "fuzzy", return_value=_mock_execute(_wizard._LOCAL_FILE)),
        patch.object(_wizard.inquirer, "text", return_value=_mock_execute(str(fw_path))),
    ):
        writes = _wizard.pick_firmware_writes(catalog_service, "xiaomi-m365", _target())

    assert len(writes) == 1
    assert writes[0].region_name == "firmware"
    assert writes[0].data == b"\x01\x02\x03"
    assert writes[0].artifact_support_status == SupportStatus.UNKNOWN


def test_pick_firmware_writes_catalog_entry_downloads_it(tmp_path: Path) -> None:
    fw_path = tmp_path / "cached.bin"
    fw_path.write_bytes(b"\xaa\xbb")
    version_entry = FirmwareVersionEntry(
        kind=FirmwareKind.DRV,
        version="1.0.0",
        urls=("https://example.invalid/a.bin",),
        sha256="0" * 64,
    )
    model_catalog = ModelFirmwareCatalog(
        model_id="xiaomi-m365", name="Xiaomi M365", versions=(version_entry,)
    )

    catalog_service = MagicMock()
    catalog_service.load_all.return_value = {"xiaomi-m365": model_catalog}
    catalog_service.download.return_value = fw_path

    with (
        patch.object(_wizard.inquirer, "checkbox", return_value=_mock_execute(["firmware"])),
        patch.object(_wizard.inquirer, "fuzzy", return_value=_mock_execute("drv:1.0.0")),
    ):
        writes = _wizard.pick_firmware_writes(catalog_service, "xiaomi-m365", _target())

    assert len(writes) == 1
    assert writes[0].artifact_id == "xiaomi-m365:drv:1.0.0"
    assert writes[0].data == b"\xaa\xbb"
    assert writes[0].artifact_support_status == SupportStatus.EXPERIMENTAL
    catalog_service.download.assert_called_once_with("xiaomi-m365", FirmwareKind.DRV, "1.0.0")


def test_pick_flash_options_mass_erase_only(monkeypatch) -> None:
    catalog_service = MagicMock()
    with (
        patch.object(
            _wizard,
            "pick_bool",
            side_effect=[True, False, False, False],  # mass_erase, write-anyway, skip_backup, force
        ),
        patch.object(_wizard, "pick_optional_text", return_value=None),
        patch.object(_wizard, "pick_optional_bool_choice", return_value=None),
        patch.object(_wizard, "pick_optional_float", return_value=None),
    ):
        options = _wizard.pick_flash_options(catalog_service, "xiaomi-m365", _target())

    assert options.mass_erase is True
    assert options.writes == ()
    catalog_service.load_all.assert_not_called()


def test_pick_flash_options_prompts_for_extract_uid_on_stm32f1(monkeypatch) -> None:
    catalog_service = MagicMock()
    stm32_target = _target(family="STM32F1")
    with (
        patch.object(
            _wizard,
            "pick_bool",
            # mass_erase, skip_backup, extract_uid, force
            side_effect=[False, False, True, False],
        ),
        patch.object(_wizard, "pick_optional_text", return_value=None),
        patch.object(_wizard, "pick_optional_bool_choice", return_value=None),
        patch.object(_wizard, "pick_optional_float", return_value=None),
        patch.object(_wizard, "pick_firmware_writes", return_value=()),
    ):
        options = _wizard.pick_flash_options(catalog_service, "xiaomi-m365", stm32_target)

    assert options.extract_uid is True


def test_pick_flash_options_does_not_prompt_for_extract_uid_on_non_stm32f1(monkeypatch) -> None:
    catalog_service = MagicMock()
    with (
        patch.object(
            _wizard,
            "pick_bool",
            # mass_erase, skip_backup, force - no extract_uid prompt for this family
            side_effect=[False, False, False],
        ),
        patch.object(_wizard, "pick_optional_text", return_value=None),
        patch.object(_wizard, "pick_optional_bool_choice", return_value=None),
        patch.object(_wizard, "pick_optional_float", return_value=None),
        patch.object(_wizard, "pick_firmware_writes", return_value=()),
    ):
        options = _wizard.pick_flash_options(catalog_service, "xiaomi-m365", _target())

    assert options.extract_uid is False
