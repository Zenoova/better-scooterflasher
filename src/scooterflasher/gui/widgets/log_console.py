"""Read-only, append-only log output shared by every tab that reports
progress (plan/flash execution, backup, verify, restore, doctor). One
widget type so log styling and behavior (monospace, auto-scroll, no
accidental editing) stays consistent everywhere it's used instead of
being reimplemented per tab.
"""

from __future__ import annotations

from PySide6.QtGui import QFontDatabase, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from scooterflasher.flashops.report import StageResult
from scooterflasher.gui.formatting import stage_result_line


class LogConsole(QPlainTextEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(10_000)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))

    def append_line(self, text: str) -> None:
        self.appendPlainText(text)
        self.moveCursor(QTextCursor.MoveOperation.End)

    def log_stage(self, result: StageResult) -> None:
        self.append_line(stage_result_line(result))

    def clear_log(self) -> None:
        self.clear()
