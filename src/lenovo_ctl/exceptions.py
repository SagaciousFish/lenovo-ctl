r"""Domain exception hierarchy for lenovo_ctl."""

from __future__ import annotations

from typing import Any


class LenovoCtlError(Exception):
    """Base error for all lenovo_ctl failures."""


class DriverNotFoundError(LenovoCtlError):
    r"""Raised when \\.\EnergyDrv or a required service/driver is missing."""


class PermissionDeniedError(LenovoCtlError):
    """Raised when an operation requires Administrator elevation."""


class UnsupportedFeatureError(LenovoCtlError):
    """Raised when the current hardware/firmware does not support a feature."""


class VerificationError(LenovoCtlError):
    """Raised when post-write hardware readback does not match the expected state."""

    def __init__(self, message: str, *, before: Any = None, after: Any = None, attempts: int = 0) -> None:
        super().__init__(message)
        self.before = before
        self.after = after
        self.attempts = attempts
