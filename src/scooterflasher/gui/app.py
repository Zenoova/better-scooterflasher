"""GUI entry point - what ``scooterflasher-gui`` (the gui-scripts entry
point in pyproject.toml) and ``python -m scooterflasher.gui.app`` run.
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from scooterflasher.gui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Better ScooterFlasher")
    window = MainWindow()
    window.resize(1200, 850)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
