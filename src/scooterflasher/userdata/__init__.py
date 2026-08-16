"""Target/family-specific user-data (configuration block) codecs.

Every codec here has explicit offsets, lengths, byte order, and magic
values, validates them, and preserves unknown bytes when editing known
fields. Offset zero is never treated as a valid signature location when no
signature was actually found — a codec that can't locate its magic bytes
raises instead of guessing.
"""
