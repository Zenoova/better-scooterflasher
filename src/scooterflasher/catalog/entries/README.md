# Firmware catalog

One YAML file per scooter model, grouped into brand folders:

```
entries/
  xiaomi/
    m365.yaml
    pro-2.yaml
  ninebot/
    g2.yaml
```

The folder name and filename are just organization for humans browsing
this tree — the file's own `model_id` field is what's actually used, and
must match a `model_id` in `src/scooterflasher/registry/profiles/`.

This catalog is maintained **in this repository only**. There is no
mechanism for a user to register their own catalog file or directory —
firmware not listed here is used via `--write <region>=<path>` at flash
time, which is never saved anywhere for reuse. To add firmware here,
open a pull request adding or editing a file below.

## Schema

```yaml
model_id: xiaomi-m365          # must match registry/profiles/xiaomi-m365.yaml
name: Xiaomi Mi Electric Scooter (M365)
versions:
  - kind: drv                  # drv | ble | bms
    version: "1.4.2"           # semantic version
    urls:                      # at least one http(s) URL, tried in order
      - https://github.com/scooterhacking/firmware/raw/main/m365/drv-1.4.2.bin
      - https://mirror.example.com/m365-drv-1.4.2.bin
    sha256: "…64 lowercase hex chars… (optional, but verified when present)"
  - kind: ble
    version: "2.1.0"
    urls:
      - https://example.com/m365-ble-2.1.0.bin
```

- `kind` — which board this firmware is for: `drv` (the ESC/motor
  controller — the original's own term, its bootloader files are literally named
  `mi_DRV.bin`/`nb_DRV.bin`), `ble` (the dashboard), or `bms` (battery
  management system — cataloged for completeness; no registry target
  exists for it yet, so `bms` entries can't be selected through
  `plan`/`flash`'s target-based flow until one does).
- `version` must be a valid semantic version (`MAJOR.MINOR.PATCH`,
  optional `-prerelease`/`+build`).
- `urls` are never fetched automatically — only via
  `scooterflasher catalogs download <model_id> <kind> <version>` or an
  explicit pick in the interactive wizard.
- `sha256` is optional but strongly recommended: when present, a
  downloaded file that doesn't match is rejected and the next URL is
  tried instead of ever being written to the flash cache.
- One `(kind, version)` pair may not repeat within a model's file.
- A 4th dotted version component seen on some BMS builds (e.g.
  `1.7.5.3`) isn't a real semver level; it's kept as build metadata
  (`1.7.5+3`) rather than dropped or misrepresented as a patch version.

## Current contents

Populated from [scooterhacking/firmware](https://github.com/scooterhacking/firmware)
(no license file in that repository as of import; treat provenance as
"reverse-engineered/community-sourced, not vendor-issued" the same way
docs/migration-from-scooterflasher.md treats the original's bundled binaries). Every `sha256`
here was computed locally from the actual downloaded bytes at import
time, not copied from anywhere. `bms`/`ble` entries exist for some models
(e.g. `ninebot-g2`) that don't have a matching registry target for that
kind — the data is real and cataloged, but `--artifact`/the wizard can't
resolve it to a flashable region until that target exists.

13 models currently covered: `xiaomi-m365`, `xiaomi-m365-pro`,
`xiaomi-pro-2`, `xiaomi-1s`, `xiaomi-essential`, `xiaomi-mi3`,
`ninebot-max`, `ninebot-es4x`, `ninebot-esx-e`, `ninebot-t15`,
`ninebot-g2`, `ninebot-f-series`, `ninebot-f2`. Not covered because
scooterhacking/firmware has no folder for them: `ninebot-f2-plus`,
`ninebot-f2-pro`, `xiaomi-4-pro`, `xiaomi-4-pro-plus`, `xiaomi-4-pro-max`
(all `support_status: experimental`/BLE-unsupported registry profiles
already, per docs/migration-from-scooterflasher.md). That upstream repo also has
`d/d18` and `d/d28` folders for scooters with no Better ScooterFlasher registry
profile at all; not imported.
