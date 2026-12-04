"""End-to-end coverage of the flash state machine against FakeBackend:
happy path, failure, cancellation-equivalent (missing confirmation), and
restore flows — no hardware involved.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.domain.enums import OperationStage, OperationStatus
from scooterflasher.domain.models import ScooterProfile, Target
from scooterflasher.flashops.plan import FlashOptions, WriteRequest, build_plan
from scooterflasher.flashops.state_machine import (
    ConfirmationRequiredError,
    FlashOperation,
    FlashOperationFailed,
)
from scooterflasher.registry.loader import DeviceRegistry

EXPERIMENTAL = "experimental_profile:experimental"


def _operation(
    profile: ScooterProfile,
    target: Target,
    backup_root: Path,
    *,
    backend: FakeBackend | None = None,
    options: FlashOptions | None = None,
    confirmed: frozenset[str] = frozenset({EXPERIMENTAL}),
) -> FlashOperation:
    options = options or FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 100, artifact_id="fw-1"),)
    )
    plan = build_plan(profile, target, options)
    return FlashOperation(
        backend or FakeBackend(),
        profile,
        target,
        plan,
        options,
        backup_root=backup_root,
        confirmed=confirmed,
    )


def test_happy_path_backup_write_verify_reset(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend()
    op = _operation(profile, target, tmp_path, backend=backend)
    report = op.run()

    assert report.status == OperationStatus.SUCCEEDED
    assert report.backup_path is not None
    assert Path(report.backup_path).exists()
    assert report.verification_results == {"firmware": True}
    assert backend.write_log == [(target.id, "firmware", 100)]
    assert backend.reset_calls == 1
    assert [s.stage for s in report.stages] == [
        OperationStage.DISCOVER,
        OperationStage.IDENTIFY,
        OperationStage.VALIDATE,
        OperationStage.BACKUP,
        OperationStage.CONFIRM,
        OperationStage.PLAN,
        OperationStage.UNLOCK,
        OperationStage.ERASE,
        OperationStage.WRITE,
        OperationStage.VERIFY,
        OperationStage.RESTORE_USER_DATA,
        OperationStage.RESET,
    ]
    assert all(s.status == OperationStatus.SUCCEEDED for s in report.stages)


def test_missing_confirmation_fails_before_touching_hardware(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend()
    op = _operation(profile, target, tmp_path, backend=backend, confirmed=frozenset())

    with pytest.raises(FlashOperationFailed) as excinfo:
        op.run()

    assert isinstance(excinfo.value.cause, ConfirmationRequiredError)
    assert EXPERIMENTAL in excinfo.value.cause.missing
    assert excinfo.value.report.status == OperationStatus.FAILED
    assert backend.write_log == []  # nothing was ever written


def test_extract_uid_never_unlocks_before_confirmations_are_granted(tmp_path: Path) -> None:
    # Reading the factory UID calls unlock(), which can mass-erase a
    # protected chip, so it must not run until everything is confirmed.
    class UnlockSpy(FakeBackend):
        unlock_calls = 0

        def unlock(self, target: Target) -> None:
            self.unlock_calls += 1
            super().unlock(target)

    profile = DeviceRegistry.load_builtin().get("xiaomi-m365")
    target = next(t for t in profile.targets if t.id.endswith("-esc"))
    backend = UnlockSpy()
    op = _operation(
        profile,
        target,
        tmp_path,
        backend=backend,
        options=FlashOptions(extract_uid=True),
        confirmed=frozenset({EXPERIMENTAL}),  # "uid_extraction" withheld
    )

    with pytest.raises(FlashOperationFailed) as excinfo:
        op.run()

    assert isinstance(excinfo.value.cause, ConfirmationRequiredError)
    assert excinfo.value.cause.missing == ["uid_extraction"]
    assert backend.unlock_calls == 0
    assert excinfo.value.report.stages[-1].stage == OperationStage.CONFIRM


def test_disconnected_backend_fails_at_discover(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend(connected=False)
    op = _operation(profile, target, tmp_path, backend=backend)

    with pytest.raises(FlashOperationFailed) as excinfo:
        op.run()

    report = excinfo.value.report
    assert report.stages[0].stage == OperationStage.DISCOVER
    assert report.stages[0].status == OperationStatus.FAILED
    assert len(report.stages) == 1  # no later stage ran


def test_target_mismatch_without_force_fails(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend(mismatched_targets={target.id})
    op = _operation(profile, target, tmp_path, backend=backend)

    with pytest.raises(FlashOperationFailed):
        op.run()

    assert backend.write_log == []


def test_target_mismatch_with_force_and_confirmation_succeeds_with_warning(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend(mismatched_targets={target.id})
    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),),
        force_hardware_mismatch=True,
    )
    plan = build_plan(profile, target, options)
    op = FlashOperation(
        backend,
        profile,
        target,
        plan,
        options,
        backup_root=tmp_path,
        confirmed=frozenset({EXPERIMENTAL, "forced_hardware_mismatch"}),
    )
    report = op.run()

    assert report.status == OperationStatus.SUCCEEDED
    assert any("force-overridden" in w for w in report.warnings)


def test_verification_failure_stops_before_reset(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend(verify_mismatch_regions={"firmware"})
    op = _operation(profile, target, tmp_path, backend=backend)

    with pytest.raises(FlashOperationFailed) as excinfo:
        op.run()

    assert backend.reset_calls == 0
    report = excinfo.value.report
    assert report.stages[-1].stage == OperationStage.VERIFY
    assert report.stages[-1].status == OperationStatus.FAILED


def test_skip_backup_without_confirmation_fails(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),),
        skip_backup=True,
    )
    op = _operation(profile, target, tmp_path, options=options, confirmed=frozenset({EXPERIMENTAL}))

    with pytest.raises(FlashOperationFailed) as excinfo:
        op.run()

    assert isinstance(excinfo.value.cause, ConfirmationRequiredError)
    assert "skip_backup" in excinfo.value.cause.missing


def test_skip_backup_with_confirmation_skips_backup_and_warns(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),),
        skip_backup=True,
    )
    op = _operation(
        profile,
        target,
        tmp_path,
        options=options,
        confirmed=frozenset({EXPERIMENTAL, "skip_backup"}),
    )
    report = op.run()

    assert report.status == OperationStatus.SUCCEEDED
    assert report.backup_path is None
    assert any("skipped" in w for w in report.warnings)


def test_protected_target_requires_unlock_confirmation_then_unlocks(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend(protected=True)
    op = _operation(profile, target, tmp_path, backend=backend, confirmed=frozenset({EXPERIMENTAL}))

    with pytest.raises(FlashOperationFailed) as excinfo:
        op.run()
    assert "unlock_protected_target" in excinfo.value.cause.missing

    backend2 = FakeBackend(protected=True)
    op2 = _operation(
        profile,
        target,
        tmp_path,
        backend=backend2,
        confirmed=frozenset({EXPERIMENTAL, "unlock_protected_target"}),
    )
    report = op2.run()
    assert report.status == OperationStatus.SUCCEEDED
    assert backend2.protected is False


def test_mass_erase_restores_userdata_from_backup(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    backend = FakeBackend()
    userdata_region = target.region("userdata")
    original_userdata = b"serial=ABC123" + b"\xff" * (userdata_region.length - 13)
    backend.write_memory(target, userdata_region, original_userdata)

    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),),
        mass_erase=True,
    )
    op = _operation(
        profile,
        target,
        tmp_path,
        backend=backend,
        options=options,
        confirmed=frozenset({EXPERIMENTAL, "mass_erase"}),
    )
    report = op.run()

    assert report.status == OperationStatus.SUCCEEDED
    restored = backend.read_memory(target, userdata_region)
    assert restored == original_userdata


def test_on_stage_callback_fires_start_and_finish_for_every_stage(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    events: list[tuple[OperationStage, OperationStatus]] = []

    def on_stage(result) -> None:  # noqa: ANN001
        events.append((result.stage, result.status))

    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),)
    )
    plan = build_plan(profile, target, options)
    op = FlashOperation(
        FakeBackend(),
        profile,
        target,
        plan,
        options,
        backup_root=tmp_path,
        confirmed=frozenset({EXPERIMENTAL}),
        on_stage=on_stage,
    )
    op.run()

    # Every stage fires twice: once RUNNING (start), once SUCCEEDED (finish).
    running = [s for s, status in events if status == OperationStatus.RUNNING]
    succeeded = [s for s, status in events if status == OperationStatus.SUCCEEDED]
    assert running == succeeded  # same stages, same order
    assert OperationStage.DISCOVER in running
    assert OperationStage.RESET in running
    assert len(events) == 2 * len(running)


def test_on_stage_callback_reports_failure(
    profile: ScooterProfile, target: Target, tmp_path: Path
) -> None:
    events: list[tuple[OperationStage, OperationStatus]] = []

    def on_stage(result) -> None:  # noqa: ANN001
        events.append((result.stage, result.status))

    op = _operation(
        profile, target, tmp_path, backend=FakeBackend(connected=False), confirmed=frozenset()
    )
    op.on_stage = on_stage

    with pytest.raises(FlashOperationFailed):
        op.run()

    assert events[-1] == (OperationStage.DISCOVER, OperationStatus.FAILED)
