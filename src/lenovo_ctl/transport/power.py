r"""Win32 kernel32 GetSystemPowerStatus wrapper."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from ..models import SystemPowerInfo


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_SYSTEM_POWER_STATUS)]
_kernel32.GetSystemPowerStatus.restype = wintypes.BOOL


def get_system_power_status() -> SystemPowerInfo | None:
    sps = _SYSTEM_POWER_STATUS()
    if not _kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
        return None
    ac_map = {0: "battery", 1: "ac", 255: "unknown"}
    return SystemPowerInfo(
        ac_online=sps.ACLineStatus == 1,
        ac_status=ac_map.get(sps.ACLineStatus, "unknown"),
        charge_pct=None if sps.BatteryLifePercent == 255 else int(sps.BatteryLifePercent),
        battery_flag=int(sps.BatteryFlag),
        charging=bool(sps.BatteryFlag & 8),
        energy_saver=bool(sps.SystemStatusFlag & 1),
    )
