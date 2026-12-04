# ScooterFlasher V2

Safety-first firmware recovery and flashing tool for electric scooters, built
around a probe → identify → validate → backup → confirm → plan → write →
verify workflow that fails closed on any ambiguity.

> **Status: alpha, under active development.** V2 is a ground-up rebuild of
> the original ScooterFlasher. Only combinations explicitly listed as
> *tested* in the [support matrix](docs/support-matrix.md) have been verified
> against real hardware. Everything else is experimental until proven
> otherwise — see [`docs/migration-from-v1.md`](docs/migration-from-v1.md).

## Safety warning

Flashing scooter firmware can permanently damage (**"brick"**) your
controller if interrupted, misconfigured, or run against the wrong profile.
ScooterFlasher V2 backs up readable flash by default, verifies every write,
and requires explicit confirmation for destructive or unverified operations
— but no software can guarantee recovery from an interrupted mass erase or a
device with read protection already enabled. Do not disconnect power or the
programming adapter during a flash operation. Read
[`docs/backup-and-recovery.md`](docs/backup-and-recovery.md) before your
first flash.

## Installation

Requires Python 3.11+ and, for on-hardware operations, a system install of
[OpenOCD](https://openocd.org/).

```console
pip install -e ".[dev]"
```

For the desktop GUI, add the `gui` extra (PySide6):

```console
pip install -e ".[gui]"
scooterflasher-gui
```

## Quick start

```console
scooterflasher doctor              # check your environment and adapter setup
scooterflasher devices list        # see supported scooter models
scooterflasher probe               # read-only hardware detection
scooterflasher plan --help         # build a dry-run flash plan
```

Every destructive command (`flash`, `restore`) requires a plan, a backup (or
an explicit acknowledged skip), and explicit confirmation before touching
flash memory.

### Interactive mode

Every hardware command (`probe`, `backup`, `plan`, `flash`, `verify`,
`restore`) also works with no flags at all when run in a real terminal:
omit `--device` (or `--target`, `--adapter`, a firmware `--write`/
`--artifact`, `--backup-dir`, or a `--confirm` token) and an arrow-key/
fuzzy-search picker fills it in, the same way this session's own prompt
input searches files. This is purely additive — every flag still works
exactly as documented for scripts and CI, where no terminal is attached.

```console
scooterflasher plan   # fuzzy-search a model, pick a target, browse firmware, confirm
```

Firmware pickers search the bundled catalog (see
[`docs/firmware-catalogs.md`](docs/firmware-catalogs.md)) for the current
model's `drv`/`ble` firmware by version and mirror — picking one downloads
it on the spot, same as an explicit `catalogs download`.

### Desktop GUI

`scooterflasher-gui` (installed with the `gui` extra) opens a PySide6
window covering the same workflow as the CLI: a persistent sidebar for
device/target/adapter selection next to Doctor, Probe, Catalog, Backup,
Plan & Flash, Verify, and Restore tabs. It calls the exact same
`flashops`/`registry`/`catalog`/`backend` services as the CLI — no
safety logic (confirmations, backup-before-write, verification) is
duplicated or bypassed for the GUI; see
[`docs/architecture.md`](docs/architecture.md) for how the layering
enforces that.

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — layers and key decisions
- [`docs/device-profiles.md`](docs/device-profiles.md) — profile schema and contribution guide
- [`docs/adapters.md`](docs/adapters.md) — wiring, permissions, adapter setup
- [`docs/firmware-catalogs.md`](docs/firmware-catalogs.md) — provenance and trust model
- [`docs/backup-and-recovery.md`](docs/backup-and-recovery.md) — recovery procedures
- [`docs/testing.md`](docs/testing.md) — simulator and hardware-in-the-loop testing
- [`docs/migration-from-v1.md`](docs/migration-from-v1.md) — behavioral and CLI differences from V1
- [`docs/support-matrix.md`](docs/support-matrix.md) — tested vs. experimental vs. unsupported

## License

GPL-3.0-or-later — see [`LICENSE`](LICENSE). ScooterFlasher V2 is a
from-scratch rebuild that reuses hardware knowledge (memory maps, protocol
quirks) reverse-engineered in the original ScooterFlasher project; see
[`docs/architecture.md`](docs/architecture.md) for attribution details.
