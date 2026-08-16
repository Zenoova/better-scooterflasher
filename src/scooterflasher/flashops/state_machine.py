"""The flash operation state machine.

Stage order: discover, identify, validate, backup, plan, confirm, unlock if
necessary, erase, write, verify, restore/preserve user data, reset, report.
Any stage failure stops the operation immediately (fail closed) and is
recorded in the returned report; nothing after a failed stage runs.

The optional ``on_stage`` callback (called once when a stage starts and
once when it finishes) exists for callers that need live progress -
namely the GUI - without changing the synchronous, single-return-value
contract every other caller (the CLI, tests) already relies on.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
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
            self._plan_stage()
            self._confirm(required_confirmations)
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
        # exists so it appears in the report timeline like every other step.
        self._run_stage(OperationStage.PLAN, lambda: None)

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
