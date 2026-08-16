from __future__ import annotations

from scooterflasher.domain.enums import OperationStage, OperationStatus
from scooterflasher.flashops.report import StageResult
from scooterflasher.gui.widgets.log_console import LogConsole


def test_starts_empty_and_read_only(qtbot) -> None:
    console = LogConsole()
    qtbot.addWidget(console)
    assert console.toPlainText() == ""
    assert console.isReadOnly() is True


def test_append_line_adds_text(qtbot) -> None:
    console = LogConsole()
    qtbot.addWidget(console)

    console.append_line("hello")
    console.append_line("world")

    assert console.toPlainText() == "hello\nworld"


def test_log_stage_formats_a_stage_result(qtbot) -> None:
    console = LogConsole()
    qtbot.addWidget(console)

    result = StageResult(
        stage=OperationStage.VERIFY, status=OperationStatus.SUCCEEDED, message="all regions match"
    )
    console.log_stage(result)

    text = console.toPlainText()
    assert "succeeded" in text
    assert "verify" in text
    assert "all regions match" in text


def test_clear_log_empties_the_console(qtbot) -> None:
    console = LogConsole()
    qtbot.addWidget(console)

    console.append_line("something")
    console.clear_log()

    assert console.toPlainText() == ""
