"""Structured operation reports.

A report is produced for every flash/backup/restore/verify operation,
whether it succeeded or failed, so failures are as traceable as successes.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from scooterflasher.domain.enums import OperationStage, OperationStatus


@dataclass
class StageResult:
    stage: OperationStage
    status: OperationStatus
    message: str = ""
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "stage": self.stage.value,
            "status": self.status.value,
            "message": self.message,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


@dataclass
class OperationReport:
    model_id: str
    target_id: str
    operation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None
    status: OperationStatus = OperationStatus.PENDING
    stages: list[StageResult] = field(default_factory=list)
    detected_chip_id: str | None = None
    backup_path: str | None = None
    artifact_hashes: dict[str, str] = field(default_factory=dict)
    verification_results: dict[str, bool] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def start_stage(self, stage: OperationStage) -> StageResult:
        result = StageResult(
            stage=stage, status=OperationStatus.RUNNING, started_at=datetime.now(UTC)
        )
        self.stages.append(result)
        return result

    def finish(self, status: OperationStatus) -> None:
        self.status = status
        self.finished_at = datetime.now(UTC)

    def as_dict(self) -> dict[str, object]:
        return {
            "operation_id": self.operation_id,
            "model_id": self.model_id,
            "target_id": self.target_id,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "status": self.status.value,
            "stages": [s.as_dict() for s in self.stages],
            "detected_chip_id": self.detected_chip_id,
            "backup_path": self.backup_path,
            "artifact_hashes": self.artifact_hashes,
            "verification_results": self.verification_results,
            "warnings": self.warnings,
        }
