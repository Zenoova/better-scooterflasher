# Changelog

All notable changes to ScooterFlasher are documented in this file. The
format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
version numbers follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Project scaffolding for the V2 rebuild: packaging (`pyproject.toml`,
  `hatchling`), quality tooling (`ruff`, `mypy`, `pytest`), CI, and an
  initial CLI skeleton (`scooterflasher doctor`, plus stubs for `devices`,
  `adapters`, `probe`, `backup`, `plan`, `flash`, `verify`, `restore`,
  `catalogs`).
