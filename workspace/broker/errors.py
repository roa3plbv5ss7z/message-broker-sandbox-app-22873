"""Typed errors raised by the broker service layer.

The HTTP adapter maps these onto status codes, while in process
callers can catch the specific subclass they care about. Keeping the
hierarchy small and explicit avoids string matching on messages.
"""

from __future__ import annotations


class BrokerError(Exception):
    """Base class for every broker level failure."""

    status = 500
    code = "broker_error"


class ValidationError(BrokerError):
    """The caller supplied a malformed topic, payload, or field."""

    status = 422
    code = "validation_failed"


class UnknownGroupError(BrokerError, KeyError):
    """A consumer group name was never registered."""

    status = 404
    code = "unknown_group"


class UnknownMessageError(BrokerError, KeyError):
    """A message sequence number does not exist in the log."""

    status = 404
    code = "unknown_message"


class DuplicateGroupError(BrokerError):
    """A consumer group was registered twice with different ownership."""

    status = 409
    code = "duplicate_group"


class PayloadTooLargeError(ValidationError):
    """A payload exceeded the configured byte ceiling."""

    status = 413
    code = "payload_too_large"


def error_body(error: BrokerError) -> dict[str, object]:
    """Render one broker error as a JSON ready mapping."""
    return {"error": error.code, "message": str(error)}


def status_for(error: BaseException) -> int:
    """Return the HTTP status that best matches one exception."""
    if isinstance(error, BrokerError):
        return error.status
    if isinstance(error, PermissionError):
        return 403
    if isinstance(error, KeyError):
        return 404
    if isinstance(error, ValueError):
        return 422
    return 500
