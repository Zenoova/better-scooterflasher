# Changelog

All notable changes to ScooterFlasher are documented in this file. The
format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
version numbers follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

V2 is a from-scratch rebuild of ScooterFlasher (see
[`docs/migration-from-v1.md`](docs/migration-from-v1.md) for the full
behavioral diff against V1). Everything below is `experimental`, not
`tested` — see [`docs/support-matrix.md`](docs/support-matrix.md).

- Packaging: installable `scooterflasher` package with a console-script
  entry point, `ruff`/`mypy`/`pytest` quality tooling, and CI on Linux,
  Windows, and macOS.
- Domain layer: typed, self-validating models for memory regions, MCU
  variants, targets, scooter profiles, and user-data layouts, plus a real
  semantic-version type (replacing V1's plain-string version comparison).
- Device registry: schema-validated YAML profiles for all 18 models
  migrated from ScooterFlasher V1, using the corrected nRF51 BLE addresses
  from `origin/pyqt6@6db108e` rather than master's incorrect layout.
- Backend abstraction: a `ProgrammingBackend` API implemented by a
  deterministic `FakeBackend` (for hardware-free testing) and an
  `OpenOCDBackend` supporting ST-Link, CMSIS-DAP, J-Link, and Raspberry Pi
  GPIO (`linuxgpiod`, ported from better-scooterflasher-fork commit
  `10e16e2`) — with regression tests for V1's false-success bug and a
  log-pattern-table mutation bug present in both V1 and its fork.
- Flash operation state machine: discover → identify → validate → backup →
  confirm → plan → unlock-if-needed → erase → write → verify →
  restore-user-data → reset → report, fully exercised against
  `FakeBackend` including failure, missing-confirmation, hardware-mismatch,
  and mass-erase-restores-userdata scenarios.
- Firmware catalog: a single bundled, version-controlled tree
  (`catalog/entries/<brand>/<model>.yaml`, one file per model — name,
  and per firmware `kind` (`drv`/`ble`/`bms`) a list of versions each
  with one or more mirror URLs and an optional sha256) maintained only in
  this repository; there is no user-configurable source and no way to
  register a local firmware for reuse. Downloads only ever happen via an
  explicit `catalogs download`, an explicit `--artifact` flag, or an
  explicit pick in the interactive wizard, trying each mirror in order
  and verifying sha256 when given. Populated with 143 firmware versions
  across 13 models, imported from
  [scooterhacking/firmware](https://github.com/scooterhacking/firmware)
  with every sha256 computed locally from the downloaded bytes at import
  time (not V1's own bundled binaries, which have no documented
  provenance — see `catalog/entries/README.md`). `catalogs list` shows
  each mirror as `Github.com (owner/repo)` / `Gitlab.com (owner/repo)` /
  its capitalized domain, recognizing raw.githubusercontent.com links as
  the same repository too.
- Interactive mode: every hardware command falls back to an arrow-key/
  fuzzy-search picker (InquirerPy) for any flag left unset in a real
  terminal — model, target, adapter (with follow-up prompts for GPIO
  pins/serial/clock), firmware (browsing the catalog or a local file),
  and a yes/no per required confirmation token. Purely additive: every
  flag still works unchanged in a non-interactive shell/CI, which gets
  the same clear "pass --x explicitly" error as before.
- User-data codecs for the ESC (STM32F1x-family) and BLE (nRF51) userdata
  layouts, with golden binary fixtures.
- Full CLI: `doctor`, `devices`, `adapters`, `probe`, `backup`, `plan`,
  `flash`, `verify`, `restore`, `catalogs`, with `--json` output and
  stable per-failure-category exit codes.
- Documentation: architecture, device-profile schema, adapter wiring,
  firmware-catalog trust model, backup/recovery procedures, testing guide,
  migration notes, and support matrix.
- Desktop GUI (`scooterflasher-gui`, installed via the `gui` extra):
  a PySide6 app covering the full workflow — a persistent sidebar for
  device/target/adapter selection next to Doctor, Probe, Catalog, Backup,
  Plan & Flash, Verify, and Restore tabs, all sharing one `AppState`. It
  is a peer of the CLI, not a layer on top of it: both call straight into
  `flashops`/`registry`/`catalog`/`backend`, and Plan & Flash/Restore
  drive the exact same `build_plan()`/`FlashOperation` state machine the
  CLI's `flash`/`restore` commands do, requiring every confirmation token
  the plan asks for before running. Hardware/network operations
  (probe, backup, catalog download, verify, flash, restore) run off the
  UI thread with live per-stage progress, using `FlashOperation`'s
  existing optional `on_stage` callback rather than a GUI-specific
  variant of the state machine.
- `probe` (CLI and GUI) now reads and displays a connected ESC's live
  userdata — serial number, total mileage, activation state, UID — the
  same information V1's `parse_userdata_esc_ram` showed, read directly
  from the target's `userdata` region instead of a separate RAM dump.
- Clone-MCU flashing: `--clone-chip` (CLI) / the "Clone chip" sidebar
  checkbox (GUI) let a GD32/AT32-equipped ESC be identified and flashed
  by wildcarding OpenOCD's CPU-tap-ID check on the stock `stm32f1x.cfg`
  target script — no non-stock OpenOCD scripts vendored, unlike V1's
  per-vendor config files. Defaults off; see `docs/migration-from-v1.md`.
- UID extraction: `--extract-uid` on `flash` (CLI, and its GUI Plan &
  Flash checkbox, and the wizard's equivalent prompt) reads the target
  MCU's factory-programmed unique ID and embeds it in the userdata being
  written, the same as V1's `--extract-uid`. Gated behind its own
  confirmation token (`uid_extraction`); STM32F1 only.

### Fixed

- ESC region addresses are now absolute STM32F1 flash addresses (from
  `0x08000000`). They had been copied from V1 as-is, but V1's numbers are
  offsets into the flash bank (`flash write_bank`), so erase and write
  were aimed at addresses with no flash bank.
- The flash state machine now checks confirmations before the plan stage.
  Previously, `--extract-uid` called `unlock()` (which can mass-erase a
  protected chip) even when required confirmations were missing.
- `FlashOptions.serial_number`/`.activation`/`.mileage_km` are now
  actually applied to the userdata region during a flash — previously
  accepted, confirmation-token-gated, and silently no-op.
- A requested serial number is now validated against its profile's
  registry-defined format (already modeled, never enforced) and a
  requested mileage against V1's 0–30000km sanity bound before either is
  written.
- The userdata patch (serial/activation/mileage/UID) no longer treats
  backed-up content from a blank/erased region as real existing userdata
  to preserve — it's now checked for the ESC magic bytes first, falling
  back to a blank block otherwise.
