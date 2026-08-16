"""Run backend/flashops calls off the UI thread.

Every button that touches hardware or the network hands its work to one
of these, so the UI stays responsive during a probe/backup/flash/download.
The caller is responsible for keeping the returned (thread, worker) pair
alive (e.g. as attributes on the widget) until a finished/failed signal
fires — PySide6 does not keep them alive on its own.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QThread, Signal

from scooterflasher.flashops.report import StageResult
from scooterflasher.flashops.state_machine import FlashOperation, FlashOperationFailed


class CallableWorker(QObject):
    """Runs one zero-argument callable and reports its outcome as a signal.

    Exceptions are deliberately caught broadly here: this is the one place
    in the codebase whose entire job is marshaling *whatever* the wrapped
    callable raises across the thread boundary as signal data, rather than
    letting it crash a background Qt thread silently.
    """

    finished = Signal(object)
    failed = Signal(object)

    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001 - see class docstring
            self.failed.emit(exc)
        else:
            self.finished.emit(result)


class FlashWorker(QObject):
    """Runs a FlashOperation, forwarding live per-stage progress."""

    stage_update = Signal(object)  # StageResult
    finished = Signal(object)  # OperationReport
    failed = Signal(object, object)  # FlashOperationFailed, OperationReport

    def __init__(
        self, build_operation: Callable[[Callable[[StageResult], None]], FlashOperation]
    ) -> None:
        super().__init__()
        self._build_operation = build_operation

    def run(self) -> None:
        operation = self._build_operation(self.stage_update.emit)
        try:
            report = operation.run()
        except FlashOperationFailed as exc:
            self.failed.emit(exc, exc.report)
        else:
            self.finished.emit(report)


def run_callable_in_thread(
    fn: Callable[[], Any],
    *,
    on_finished: Callable[[Any], None],
    on_failed: Callable[[Any], None],
) -> tuple[QThread, CallableWorker]:
    thread = QThread()
    worker = CallableWorker(fn)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.finished.connect(on_finished)
    worker.failed.connect(on_failed)
    worker.finished.connect(thread.quit)
    worker.failed.connect(thread.quit)
    worker.finished.connect(worker.deleteLater)
    worker.failed.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return thread, worker


def run_flash_operation_in_thread(
    build_operation: Callable[[Callable[[StageResult], None]], FlashOperation],
    *,
    on_stage: Callable[[StageResult], None],
    on_finished: Callable[[Any], None],
    on_failed: Callable[[Any, Any], None],
) -> tuple[QThread, FlashWorker]:
    thread = QThread()
    worker = FlashWorker(build_operation)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.stage_update.connect(on_stage)
    worker.finished.connect(on_finished)
    worker.failed.connect(on_failed)
    worker.finished.connect(thread.quit)
    worker.failed.connect(thread.quit)
    worker.finished.connect(worker.deleteLater)
    worker.failed.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return thread, worker
