"""Multi-source firmware/device artifact catalogs.

Separates application releases, device profiles, firmware metadata, and
binary artifacts from ordered catalog sources (builtin, community, local
override) with deterministic precedence and visible conflict reporting.
Nothing here performs a network request except an explicit ``catalogs
update``/download call.
"""
