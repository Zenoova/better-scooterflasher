"""The flash operation state machine: discover, identify, validate, backup,
plan, confirm, unlock if necessary, erase, write, verify, restore/preserve
user data, reset, and report. Fails closed on any ambiguity.
"""
