from __future__ import annotations

from scooterflasher.gui import app as app_module


def test_main_builds_app_and_window_and_returns_exec_result(monkeypatch) -> None:
    calls: dict[str, object] = {}

    class _FakeApp:
        def __init__(self, argv: list[str]) -> None:
            calls["argv"] = argv

        def setApplicationName(self, name: str) -> None:
            calls["application_name"] = name

        def exec(self) -> int:
            return 42

    class _FakeWindow:
        def __init__(self) -> None:
            calls["window_created"] = True

        def resize(self, width: int, height: int) -> None:
            calls["size"] = (width, height)

        def show(self) -> None:
            calls["shown"] = True

    monkeypatch.setattr(app_module, "QApplication", _FakeApp)
    monkeypatch.setattr(app_module, "MainWindow", _FakeWindow)

    result = app_module.main()

    assert result == 42
    assert calls["application_name"] == "Better ScooterFlasher"
    assert calls["window_created"] is True
    assert calls["shown"] is True
    assert calls["size"] == (1200, 850)
