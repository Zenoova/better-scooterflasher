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
  variants, targets, scooter profiles, firmware artifacts, and user-data
  layouts, plus a real semantic-version type (replacing V1's plain-string
  version comparison).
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
  plan → confirm → unlock-if-needed → erase → write → verify →
  restore-user-data → reset → report, fully exercised against
  `FakeBackend` including failure, missing-confirmation, hardware-mismatch,
  and mass-erase-restores-userdata scenarios.
- Multi-source firmware catalog (builtin/local/remote) with deterministic
  precedence, visible conflict reporting, and download only on explicit
  user action; the builtin catalog intentionally ships with zero
  artifacts (V1's bundled binaries have no documented provenance). Each
  artifact can list multiple mirror URLs, tried in order on download;
  `catalogs list` shows each one as `Github.com (owner/repo)` /
  `Gitlab.com (owner/repo)` / its capitalized domain.
- Interactive mode: every hardware command falls back to an arrow-key/
  fuzzy-search picker (InquirerPy) for any flag left unset in a real
  terminal — model, target, adapter (with follow-up prompts for GPIO
  pins/serial/clock), firmware (browsing the merged catalog or a local
  file), and a yes/no per required confirmation token. Purely additive:
  every flag still works unchanged in a non-interactive shell/CI, which
  gets the same clear "pass --x explicitly" error as before.
- User-data codecs for the ESC (STM32F1x-family) and BLE (nRF51) userdata
  layouts, with golden binary fixtures.
- Full CLI: `doctor`, `devices`, `adapters`, `probe`, `backup`, `plan`,
  `flash`, `verify`, `restore`, `catalogs`, with `--json` output and
  stable per-failure-category exit codes.
- Documentation: architecture, device-profile schema, adapter wiring,
  firmware-catalog trust model, backup/recovery procedures, testing guide,
  migration notes, and support matrix.
