from __future__ import annotations

from pathlib import Path

import pytest

from scooterflasher.backend.fake import FakeBackend
from scooterflasher.domain.enums import OperationStatus
from scooterflasher.flashops.plan import FlashOptions, WriteRequest, build_plan
from scooterflasher.flashops.state_machine import FlashOperation
from scooterflasher.gui.workers import run_callable_in_thread, run_flash_operation_in_thread


def test_run_callable_in_thread_success(qtbot) -> None:
    results = []
    thread, worker = run_callable_in_thread(
        lambda: 1 + 1, on_finished=results.append, on_failed=results.append
    )
    # Wait on the signal outcome, not thread.isRunning(): the thread is
    # wired to delete itself via deleteLater() right after finishing, so
    # polling the (possibly already-deleted) QThread handle afterwards is
    # not a safe synchronization point - the signal callback is.
    qtbot.waitUntil(lambda: len(results) == 1, timeout=2000)
    assert results == [2]


def test_run_callable_in_thread_failure(qtbot) -> None:
    results = []

    def boom():
        raise ValueError("simulated failure")

    thread, worker = run_callable_in_thread(
        boom, on_finished=results.append, on_failed=results.append
    )
    # Wait on the signal outcome, not thread.isRunning(): the thread is
    # wired to delete itself via deleteLater() right after finishing, so
    # polling the (possibly already-deleted) QThread handle afterwards is
    # not a safe synchronization point - the signal callback is.
    qtbot.waitUntil(lambda: len(results) == 1, timeout=2000)
    assert isinstance(results[0], ValueError)


@pytest.fixture
def profile_and_target():
    from scooterflasher.registry.loader import DeviceRegistry

    registry = DeviceRegistry.load_builtin()
    profile = registry.get("ninebot-g2")
    return profile, profile.targets[0]


def test_run_flash_operation_in_thread_success(qtbot, profile_and_target, tmp_path: Path) -> None:
    profile, target = profile_and_target
    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),)
    )
    plan = build_plan(profile, target, options)
    confirmed = frozenset(plan.confirmations_required)

    def build_operation(on_stage):
        return FlashOperation(
            FakeBackend(),
            profile,
            target,
            plan,
            options,
            backup_root=tmp_path,
            confirmed=confirmed,
            on_stage=on_stage,
        )

    stages = []
    outcomes = []
    thread, worker = run_flash_operation_in_thread(
        build_operation,
        on_stage=stages.append,
        on_finished=outcomes.append,
        on_failed=lambda exc, report: outcomes.append(("failed", exc, report)),
    )
    # Wait on the signal outcome, not thread.isRunning(): the thread is
    # wired to delete itself via deleteLater() right after finishing, so
    # polling the (possibly already-deleted) QThread handle afterwards is
    # not a safe synchronization point - the signal callback is.
    qtbot.waitUntil(lambda: len(outcomes) == 1, timeout=2000)

    report = outcomes[0]
    assert report.status == OperationStatus.SUCCEEDED
    assert len(stages) > 0  # live per-stage updates were forwarded


def test_run_flash_operation_in_thread_failure(qtbot, profile_and_target, tmp_path: Path) -> None:
    profile, target = profile_and_target
    options = FlashOptions(
        writes=(WriteRequest(region_name="firmware", data=b"\x01" * 10, artifact_id="fw-1"),)
    )
    plan = build_plan(profile, target, options)

    def build_operation(on_stage):
        return FlashOperation(
            FakeBackend(),
            profile,
            target,
            plan,
            options,
            backup_root=tmp_path,
            confirmed=frozenset(),  # missing confirmations -> fails
            on_stage=on_stage,
        )

    outcomes = []
    thread, worker = run_flash_operation_in_thread(
        build_operation,
        on_stage=lambda _r: None,
        on_finished=lambda report: outcomes.append(("finished", report)),
        on_failed=lambda exc, report: outcomes.append(("failed", exc, report)),
    )
    # Wait on the signal outcome, not thread.isRunning(): the thread is
    # wired to delete itself via deleteLater() right after finishing, so
    # polling the (possibly already-deleted) QThread handle afterwards is
    # not a safe synchronization point - the signal callback is.
    qtbot.waitUntil(lambda: len(outcomes) == 1, timeout=2000)

    assert outcomes[0][0] == "failed"
    assert outcomes[0][2].status == OperationStatus.FAILED
