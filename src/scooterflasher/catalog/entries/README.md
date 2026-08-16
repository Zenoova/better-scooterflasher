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
  controller — V1's own term, its bootloader files are literally named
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

Currently empty — no firmware has been added to this catalog yet.
