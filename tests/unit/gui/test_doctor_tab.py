from __future__ import annotations

from PySide6.QtCore import Qt

from scooterflasher.diagnostics import run_checks
from scooterflasher.gui.widgets.doctor_tab import DoctorTab


def test_runs_automatically_on_construction(qtbot) -> None:
    tab = DoctorTab()
    qtbot.addWidget(tab)

    expected = run_checks()
    assert tab.table.rowCount() == len(expected)
    assert tab.status_label.text() != "Not run yet"


def test_table_rows_match_check_results(qtbot) -> None:
    tab = DoctorTab()
    qtbot.addWidget(tab)

    expected = run_checks()
    for row, check in enumerate(expected):
        assert tab.table.item(row, 0).text() == check.name
        assert tab.table.item(row, 1).text() == ("OK" if check.ok else "FAIL")
        assert tab.table.item(row, 2).text() == check.detail


def test_status_label_reflects_overall_result(qtbot) -> None:
    tab = DoctorTab()
    qtbot.addWidget(tab)

    all_ok = all(check.ok for check in run_checks())
    expected_text = "All checks passed" if all_ok else "Some checks failed"
    assert tab.status_label.text() == expected_text


def test_run_button_re_runs_checks(qtbot) -> None:
    tab = DoctorTab()
    qtbot.addWidget(tab)

    row_count_before = tab.table.rowCount()
    qtbot.mouseClick(tab.run_button, Qt.MouseButton.LeftButton)

    assert tab.table.rowCount() == row_count_before
