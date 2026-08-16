"""Errors raised by user-data codecs."""

from __future__ import annotations


class UserDataError(Exception):
    """Base class for user-data codec errors."""


class SignatureNotFoundError(UserDataError):
    """The expected magic bytes were not found. Never treat offset 0 as a
    fallback location when this is raised."""


class DuplicateSignatureError(UserDataError):
    """The magic bytes were found at more than one offset; the true config
    block location is ambiguous, so this must fail rather than guess."""


class IncorrectSizeError(UserDataError):
    """The blob is not the exact expected length for this layout."""


class TruncatedDataError(UserDataError):
    """A field's offset+length extends past the end of the available data."""


class InvalidAsciiError(UserDataError):
    """A field expected to be ASCII text contained non-ASCII bytes."""


class InvalidFieldError(UserDataError):
    """A value being serialized does not fit the field it's being written to."""
