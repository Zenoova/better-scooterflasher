"""The flash operation state machine.

Stage order: discover, identify, validate, backup, confirm, plan, unlock if
necessary, erase, write, verify, restore/preserve user data, reset, report.
Any stage failure stops the operation immediately (fail closed) and is
recorded in the returned report; nothing after a failed stage runs.

Confirm must stay ahead of plan: the plan stage can call
``backend.unlock()`` (to read the factory UID), which can mass-erase a
protected chip.

The plan stage also folds any requested serial_number/activation/
mileage_km/extract_uid change into a real WriteRequest for the userdata
region (see _apply_userdata_patch) - build_plan() itself can't do this,
since preserving whatever userdata already exists (and, for extract_uid,
reading the MCU's factory UID register) requires hardware access, which
build_plan() deliberately has none of.

The optional ``on_stage`` callback (called once when a stage starts and
once when it finishes) exists for callers that need live progress -
namely the GUI - without changing the synchronous, single-return-value
contract every other caller (the CLI, tests) already relies on.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

from scooterflasher.backend.base import ProgrammingBackend
from scooterflasher.backend.errors import BackendError, TargetMismatchError, VerificationError
from scooterflasher.domain.enums import OperationStage, OperationStatus, RegionKind
from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.flashops.backup import write_backup
from scooterflasher.flashops.plan import FlashOptions, FlashPlan
from scooterflasher.flashops.report import OperationReport, StageResult
from scooterflasher.flashops.userdata_read import build_esc_userdata_patch, read_stm32_uid
from scooterflasher.userdata import esc

_T = TypeVar("_T")


class ConfirmationRequiredError(Exception):
    """One or more required confirmations were not granted."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(
            "the following confirmations are required before proceeding: " + ", ".join(missing)
        )


class FlashOperationFailed(Exception):
    """Wraps the cause of a failed operation together with its partial report."""

    def __init__(self, report: OperationReport, cause: Exception) -> None:
        self.report = report
        self.cause = cause
        super().__init__(str(cause))


class FlashOperation:
    def __init__(
        self,
        backend: ProgrammingBackend,
        profile: ScooterProfile,
        target: Target,
        plan: FlashPlan,
        options: FlashOptions,
        *,
        backup_root: Path,
        confirmed: frozenset[str] = frozenset(),
        on_stage: Callable[[StageResult], None] | None = None,
    ) -> None:
        self.backend = backend
        self.profile = profile
        self.target = target
        self.plan = plan
        self.options = options
        self.backup_root = backup_root
        self.confirmed = confirmed
        self.on_stage = on_stage
        self.report = OperationReport(model_id=profile.model_id, target_id=target.id)
        self._backup_region_data: dict[str, bytes] = {}

    def run(self) -> OperationReport:
        try:
            self._discover()
            self._identify()
            required_confirmations = self._validate()
            self._backup()
            self._confirm(required_confirmations)
            self._plan_stage()
            self._unlock_if_needed()
            self._erase()
            self._write()
            self._verify()
            self._restore_user_data()
            self._reset()
        except Exception as exc:
            self.report.finish(OperationStatus.FAILED)
            raise FlashOperationFailed(self.report, exc) from exc

        self.report.finish(OperationStatus.SUCCEEDED)
        return self.report

    def _run_stage(self, stage: OperationStage, fn: Callable[[], _T]) -> _T:
        result = self.report.start_stage(stage)
        if self.on_stage is not None:
            self.on_stage(result)  # stage started
        try:
            value = fn()
        except Exception as exc:
            result.status = OperationStatus.FAILED
            result.message = str(exc)
            raise
        else:
            result.status = OperationStatus.SUCCEEDED
            return value
        finally:
            result.finished_at = datetime.now(UTC)
            if self.on_stage is not None:
                self.on_stage(result)  # stage finished (success or failure)

    def _discover(self) -> None:
        def _do() -> None:
            probe = self.backend.probe()
            if not probe.connected:
                raise BackendError("adapter reported not connected")

        self._run_stage(OperationStage.DISCOVER, _do)

    def _identify(self) -> None:
        def _do() -> None:
            result = self.backend.identify(self.target)
            self.report.detected_chip_id = result.detected_chip_id
            if not result.matches_expected and not self.options.force_hardware_mismatch:
                raise TargetMismatchError(
                    f"detected chip {result.detected_chip_id!r} does not match "
                    f"expected target {self.target.id!r}; pass the forced-mismatch "
                    "override with explicit confirmation if this is intentional"
                )
            if not result.matches_expected:
                self.report.warnings.append(
                    f"hardware mismatch on {self.target.id!r} was force-overridden by the caller"
                )

        self._run_stage(OperationStage.IDENTIFY, _do)

    def _validate(self) -> list[str]:
        def _do() -> list[str]:
            required = list(self.plan.confirmations_required)
            protected = self.backend.is_protected(self.target)
            if protected:
                required.append("unlock_protected_target")
                self.report.warnings.append(
                    "target reports read/write protection enabled: a backup may be "
                    "incomplete and unlocking may erase data"
                )
            return required

        return self._run_stage(OperationStage.VALIDATE, _do)

    def _backup(self) -> None:
        def _do() -> None:
            if self.options.skip_backup:
                if "skip_backup" not in self.confirmed:
                    raise ConfirmationRequiredError(["skip_backup"])
                self.report.warnings.append("backup was skipped by explicit confirmation")
                return

            region_data: dict[str, bytes] = {
                region.name: self.backend.read_memory(self.target, region)
                for region in self.target.regions
            }
            self._backup_region_data = region_data

            backup_dir, manifest = write_backup(
                self.backup_root, self.profile.model_id, self.target.id, region_data
            )
            self.report.backup_path = str(backup_dir)
            self.report.artifact_hashes.update(manifest.regions)

        self._run_stage(OperationStage.BACKUP, _do)

    def _plan_stage(self) -> None:
        # The plan itself was already computed by build_plan(); this stage
        # appears in the report timeline like every other step, and is also
        # where a requested serial/activation/mileage change gets turned
        # into a real userdata WriteRequest - build_plan() can't do this
        # itself, since it has no hardware access to read the existing
        # userdata to preserve (see _apply_userdata_patch's docstring).
        self._run_stage(OperationStage.PLAN, self._apply_userdata_patch)

    def _apply_userdata_patch(self) -> None:
        """Fold options.serial_number/activation/mileage_km/extract_uid
        into a real WriteRequest for the userdata region, preserving
        every other byte of whatever userdata already exists.

        This can't happen in build_plan() (a pure, hardware-free preview):
        preserving the *existing* userdata requires reading it, and
        extract_uid requires reading the MCU's factory UID register -
        both need a backend. Base content, in priority order: an explicit
        --write/--artifact already targeting the same region (patched on
        top of, so a fully custom blob can still have one field tweaked),
        then this operation's own pre-write backup of that region, then -
        only if neither is available - a blank block (matching what the original
        always did). Because the exact bytes aren't known until here, the
        plan preview shown before confirming doesn't reflect them; a
        warning is recorded in the report to make that visible after the
        fact too.
        """
        wants_userdata_change = (
            self.options.serial_number is not None
            or self.options.activation is not None
            or self.options.mileage_km is not None
            or self.options.extract_uid
        )
        if not wants_userdata_change:
            return

        rule = self.profile.serial_number_rule
        existing_write = (
            next((w for w in self.options.writes if w.region_name == rule.region), None)
            if rule is not None
            else None
        )
        backed_up = self._backup_region_data.get(rule.region) if rule is not None else None
        if existing_write is not None:
            base = existing_write.data
        elif backed_up is not None and backed_up[: len(esc.MAGIC)] == esc.MAGIC:
            # A backup ran and read *something*, but that something is only
            # usable as a base if it's actually a recognizable ESC blob -
            # backup() captures every region unconditionally, including a
            # blank/erased one, which has no magic and would otherwise be
            # silently treated as "existing userdata to preserve".
            base = backed_up
        else:
            base = esc.create_blank()
            if rule is not None:
                self.report.warnings.append(
                    "no existing userdata available to preserve (backup was "
                    "skipped, the region was unreadable, or its content has "
                    "no recognized magic) - the serial/activation/mileage/uid "
                    "patch starts from a blank block"
                )

        uid = read_stm32_uid(self.backend, self.target) if self.options.extract_uid else None

        patch_write = build_esc_userdata_patch(
            self.profile,
            self.target,
            base=base,
            serial=self.options.serial_number,
            mileage_km=self.options.mileage_km,
            activated=self.options.activation,
            uid=uid,
        )
        other_writes = tuple(
            w for w in self.options.writes if w.region_name != patch_write.region_name
        )
        self.options = replace(self.options, writes=(*other_writes, patch_write))
        self.report.warnings.append(
            "userdata (serial/activation/mileage/uid) patch was computed from "
            "live device content at execution time; the plan preview shown "
            "before confirming does not reflect its exact bytes"
        )

    def _confirm(self, required_confirmations: list[str]) -> None:
        def _do() -> None:
            missing = [c for c in required_confirmations if c not in self.confirmed]
            if missing:
                raise ConfirmationRequiredError(missing)

        self._run_stage(OperationStage.CONFIRM, _do)

    def _unlock_if_needed(self) -> None:
        def _do() -> None:
            if self.backend.is_protected(self.target):
                self.backend.unlock(self.target)

        self._run_stage(OperationStage.UNLOCK, _do)

    def _erase(self) -> None:
        def _do() -> None:
            self.backend.halt(self.target)
            if self.options.mass_erase:
                self.backend.erase(self.target, None)
            else:
                for write in self.options.writes:
                    region = self.target.region(write.region_name)
                    self.backend.erase(self.target, region)

        self._run_stage(OperationStage.ERASE, _do)

    def _write(self) -> None:
        def _do() -> None:
            for write in self.options.writes:
                region = self.target.region(write.region_name)
                self.backend.write_memory(self.target, region, write.data)
                if write.artifact_id:
                    self.report.artifact_hashes[write.artifact_id] = hashlib.sha256(
                        write.data
                    ).hexdigest()

        self._run_stage(OperationStage.WRITE, _do)

    def _verify(self) -> None:
        def _do() -> None:
            for write in self.options.writes:
                region = self.target.region(write.region_name)
                ok = self.backend.verify_memory(self.target, region, write.data)
                self.report.verification_results[write.region_name] = ok
                if not ok:
                    raise VerificationError(
                        f"verification failed for region {write.region_name!r} "
                        f"on target {self.target.id!r}"
                    )

        self._run_stage(OperationStage.VERIFY, _do)

    def _restore_user_data(self) -> None:
        def _do() -> None:
            if not self.options.mass_erase or not self._backup_region_data:
                return
            written_regions = {w.region_name for w in self.options.writes}
            for region in self.target.regions:
                if region.kind != RegionKind.USERDATA or region.name in written_regions:
                    continue
                original = self._backup_region_data.get(region.name)
                if original is not None:
                    self.backend.write_memory(self.target, region, original)

        self._run_stage(OperationStage.RESTORE_USER_DATA, _do)

    def _reset(self) -> None:
        self._run_stage(OperationStage.RESET, lambda: self.backend.reset(self.target))
