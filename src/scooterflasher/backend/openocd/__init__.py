"""The OpenOCD programming backend.

Ported from the original ScooterFlasher as a behavioral reference only — see
docs/migration-from-scooterflasher.md for the specific defects this backend fixes:
the false-success bug (exit code ignored, an uninitialized/overwritten
failure flag), the log-pattern table mutating itself while parsing, and
obsolete Tcl (mem2array/expr bracing) that fails on modern OpenOCD.
"""
