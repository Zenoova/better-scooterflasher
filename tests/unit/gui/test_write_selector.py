from __future__ import annotations

from pathlib import Path

from scooterflasher.catalog.service import CatalogService
from scooterflasher.domain.enums import FirmwareKind
from scooterflasher.gui.state import AppState
from scooterflasher.gui.widgets.write_selector import WriteSelector
from scooterflasher.registry.loader import DeviceRegistry

MODEL_YAML = """
model_id: ninebot-g2
name: Ninebot G2
versions:
  - kind: drv
    version: "1.0.0"
    urls: ["https://example.invalid/a.bin"]
"""


def _select_g2(state: AppState) -> None:
    registry = DeviceRegistry.load_builtin()
    profile = registry.get("ninebot-g2")
    state.set_profile(profile)


def test_rebuild_creates_one_row_per_region(qtbot) -> None:
    state = AppState()
    selector = WriteSelector(state)
    qtbot.addWidget(selector)

    _select_g2(state)

    assert set(selector._rows) == {"bootloader", "firmware", "userdata"}


def test_no_selections_when_target_is_none(qtbot) -> None:
    state = AppState()
    selector = WriteSelector(state)
    qtbot.addWidget(selector)
    assert selector.selections() == []


def test_local_file_selection(qtbot, tmp_path: Path) -> None:
    state = AppState()
    _select_g2(state)
    selector = WriteSelector(state)
    qtbot.addWidget(selector)

    row = selector._rows["firmware"]
    local_index = row.source_combo.findData("local")
    row.source_combo.setCurrentIndex(local_index)
    row.path_edit.setText(str(tmp_path / "fw.bin"))

    selections = selector.selections()
    assert len(selections) == 1
    assert selections[0].region_name == "firmware"
    assert selections[0].local_path == tmp_path / "fw.bin"


def test_blank_local_path_produces_no_selection(qtbot) -> None:
    state = AppState()
    _select_g2(state)
    selector = WriteSelector(state)
    qtbot.addWidget(selector)

    row = selector._rows["firmware"]
    row.source_combo.setCurrentIndex(row.source_combo.findData("local"))

    assert selector.selections() == []


def test_catalog_selection_when_model_has_catalog_entries(qtbot, tmp_path: Path) -> None:
    entries_root = tmp_path / "entries"
    entries_root.mkdir()
    (entries_root / "g2.yaml").write_text(MODEL_YAML)

    state = AppState()
    state.catalog_service = CatalogService(cache_base=tmp_path / "cache", entries_root=entries_root)
    _select_g2(state)
    selector = WriteSelector(state)
    qtbot.addWidget(selector)

    row = selector._rows["firmware"]
    catalog_index = row.source_combo.findData("catalog")
    assert catalog_index != -1
    row.source_combo.setCurrentIndex(catalog_index)

    selections = selector.selections()
    assert len(selections) == 1
    assert selections[0].catalog_kind == FirmwareKind.DRV
    assert selections[0].catalog_version == "1.0.0"


def test_no_catalog_option_when_model_has_no_catalog_entries(qtbot, tmp_path: Path) -> None:
    state = AppState()
    state.catalog_service = CatalogService(
        cache_base=tmp_path / "cache", entries_root=tmp_path / "empty"
    )
    _select_g2(state)
    selector = WriteSelector(state)
    qtbot.addWidget(selector)

    row = selector._rows["firmware"]
    assert row.source_combo.findData("catalog") == -1
