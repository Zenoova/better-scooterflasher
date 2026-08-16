from __future__ import annotations

from scooterflasher.catalog.models import FirmwareVersionEntry, ModelFirmwareCatalog
from scooterflasher.domain.enums import FirmwareKind
from scooterflasher.gui.formatting import (
    catalog_entry_label,
    confirmation_description,
    device_choice_label,
    firmware_version_label,
    plan_summary_lines,
    report_summary_lines,
    stage_result_line,
    target_choice_label,
)
from scooterflasher.registry.loader import DeviceRegistry


def test_device_choice_label() -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("xiaomi-m365")
    label = device_choice_label(profile)
    assert "xiaomi-m365" in label
    assert profile.display_name in label
    assert profile.manufacturer in label


def test_target_choice_label() -> None:
    registry = DeviceRegistry.load_builtin()
    target = registry.get("xiaomi-m365").targets[0]
    label = target_choice_label(target)
    assert target.id in label
    assert target.mcu.name in label


def test_plan_summary_lines_include_items_and_confirmations() -> None:
    from scooterflasher.flashops.plan import FlashOptions, build_plan

    registry = DeviceRegistry.load_builtin()
    profile = registry.get("ninebot-g2")
    target = profile.targets[0]
    options = FlashOptions(mass_erase=True)
    plan = build_plan(profile, target, options)

    lines = plan_summary_lines(plan)
    joined = "\n".join(lines)
    assert plan.model_id in joined
    assert "erase" in joined
    assert any("*" in line for line in lines)


def test_report_summary_lines() -> None:
    from scooterflasher.domain.enums import OperationStatus
    from scooterflasher.flashops.report import OperationReport

    report = OperationReport(model_id="xiaomi-m365", target_id="xiaomi-m365-esc")
    report.status = OperationStatus.SUCCEEDED
    report.backup_path = "/tmp/some-backup"
    report.verification_results = {"firmware": True}
    report.warnings = ["something to note"]

    lines = report_summary_lines(report)
    joined = "\n".join(lines)
    assert "succeeded" in joined
    assert "/tmp/some-backup" in joined
    assert "firmware: OK" in joined
    assert "something to note" in joined


def test_stage_result_line() -> None:
    from scooterflasher.domain.enums import OperationStage, OperationStatus
    from scooterflasher.flashops.report import StageResult

    result = StageResult(
        stage=OperationStage.BACKUP, status=OperationStatus.RUNNING, message="reading flash"
    )
    line = stage_result_line(result)
    assert "running" in line
    assert "backup" in line
    assert "reading flash" in line


def test_catalog_entry_label() -> None:
    catalog = ModelFirmwareCatalog(
        model_id="xiaomi-m365",
        name="Xiaomi M365",
        versions=(
            FirmwareVersionEntry(
                kind=FirmwareKind.DRV, version="1.0.0", urls=("https://example.com/a.bin",)
            ),
        ),
    )
    label = catalog_entry_label("xiaomi-m365", catalog)
    assert "xiaomi-m365" in label
    assert "1 versions" in label


def test_firmware_version_label_shows_mirror() -> None:
    label = firmware_version_label(
        "drv", "1.4.2", ("https://github.com/scooterhacking/firmware/raw/main/m365/x.bin",)
    )
    assert "drv" in label
    assert "1.4.2" in label
    assert "Github.com (scooterhacking/firmware)" in label


def test_firmware_version_label_no_mirrors() -> None:
    label = firmware_version_label("ble", "1.0.0", ())
    assert "no mirrors" in label


def test_confirmation_description_known_and_prefixed_and_fallback() -> None:
    assert "whole target" in confirmation_description("mass_erase")
    assert "experimental" in confirmation_description("experimental_profile:experimental")
    assert "my-fw" in confirmation_description("unverified_artifact:my-fw")
    assert confirmation_description("something_else") == "something_else"
