"""Pure text-formatting helpers shared by GUI widgets.

Kept free of any Qt import so they're trivially unit-testable and so the
actual widget code stays thin (a widget calls these, then just sets text
on a label/list — it doesn't itself decide how to phrase anything).
"""

from __future__ import annotations

from scooterflasher.catalog.models import ModelFirmwareCatalog
from scooterflasher.catalog.sources import format_source_label
from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.flashops.plan import FlashPlan
from scooterflasher.flashops.report import OperationReport, StageResult


def device_choice_label(profile: ScooterProfile) -> str:
    return f"{profile.model_id} — {profile.display_name} ({profile.manufacturer})"


def target_choice_label(target: Target) -> str:
    return f"{target.id} ({target.mcu.name}, {target.protocol})"


def plan_summary_lines(plan: FlashPlan) -> list[str]:
    lines = [f"Model: {plan.model_id}    Target: {plan.target_id}"]
    lines.append(f"Backup required: {'yes' if plan.backup_required else 'no'}")
    if plan.warnings:
        lines.append("Warnings:")
        lines += [f"  - {w}" for w in plan.warnings]
    lines.append("Items:")
    for item in plan.items:
        size = f" ({item.size_bytes} bytes)" if item.size_bytes is not None else ""
        artifact = f" [{item.artifact_id}]" if item.artifact_id else ""
        lines.append(f"  {item.action:<8} {item.region_name}{size}{artifact}")
    return lines


def report_summary_lines(report: OperationReport) -> list[str]:
    lines = [f"Status: {report.status.value}"]
    for stage in report.stages:
        lines.append(f"  {stage_result_line(stage)}")
    if report.backup_path:
        lines.append(f"Backup: {report.backup_path}")
    if report.verification_results:
        for region, ok in report.verification_results.items():
            lines.append(f"Verify {region}: {'OK' if ok else 'FAILED'}")
    if report.warnings:
        lines.append("Warnings:")
        lines += [f"  - {w}" for w in report.warnings]
    return lines


def stage_result_line(result: StageResult) -> str:
    return f"{result.status.value:<10} {result.stage.value:<20} {result.message}"


def catalog_entry_label(model_id: str, catalog: ModelFirmwareCatalog) -> str:
    return f"{model_id} — {catalog.name} ({len(catalog.versions)} versions)"


def firmware_version_label(kind: str, version: str, urls: tuple[str, ...]) -> str:
    mirrors = ", ".join(format_source_label(u) for u in urls) if urls else "no mirrors"
    return f"{kind:<4} {version:<16} {mirrors}"


def confirmation_description(token: str) -> str:
    # Shared with the CLI wizard's phrasing (scooterflasher.cli._wizard),
    # duplicated here rather than imported since the wizard module pulls in
    # InquirerPy, which the GUI has no reason to depend on.
    descriptions = {
        "mass_erase": "Erase the whole target, not just the regions being written.",
        "skip_backup": "Do NOT back up readable memory before writing.",
        "serial_number_change": "Change the serial number.",
        "activation_state_change": "Change the activation state.",
        "mileage_change": "Change the odometer value.",
        "forced_hardware_mismatch": (
            "Proceed even though the detected chip doesn't match the profile."
        ),
        "unlock_protected_target": "Unlock a protected target — this can erase its data.",
    }
    if token in descriptions:
        return descriptions[token]
    if token.startswith("experimental_profile:"):
        status = token.split(":", 1)[1]
        return f"This profile is marked {status!r} — not tested against real hardware."
    if token.startswith("unverified_artifact:"):
        artifact_id = token.split(":", 1)[1]
        return f"Firmware {artifact_id!r} has no verified provenance."
    return token
