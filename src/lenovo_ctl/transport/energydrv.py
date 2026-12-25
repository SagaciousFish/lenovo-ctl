r"""Win32 DeviceIoControl transport for \\.\EnergyDrv (AcpiVpc.sys)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import struct
from typing import Any, Protocol

from ..exceptions import DriverNotFoundError, LenovoCtlError, PermissionDeniedError

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

ENERGYDRV_PATH = r"\\.\EnergyDrv"

# AcpiVpc.sys / EnergyDrv IOCTL codes (verified against IdeaFanPlugin.dll,
# IdeaNotebookAddin.dll, and PowerBattery.dll)
IOCTL_ENERGYDRV_CONTROL = 0x831020C0
IOCTL_ENERGYDRV_INFO = 0x831020C4
IOCTL_ENERGYDRV_DEVINFO = 0x831020DC
IOCTL_ENERGYDRV_ALSCONTROL = 0x831020E8
IOCTL_PMDRV_BATCONTROL = 0x831020F8
IOCTL_PMDRV_BATTERYVERSION = 0x83102120
IOCTL_PMDRV_BATTERYINFOGSBI = 0x83102138
IOCTL_ENERGYDRV_KBLCCONTROL = 0x83102144
IOCTL_ENERGYDRV_KBLRCONTROL = 0x83102154

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
_kernel32.CreateFileW.restype = ctypes.c_void_p
_kernel32.DeviceIoControl.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
_kernel32.DeviceIoControl.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
_kernel32.CloseHandle.restype = wintypes.BOOL


def _raise_win32_error(context: str, err: int) -> None:
    if err == 5:
        raise PermissionDeniedError(f"{context}: 拒绝访问，请以管理员身份运行")
    if err == 2:
        raise DriverNotFoundError(
            rf"{context}: 未找到 \\.\EnergyDrv 设备，请确认 AcpiVpc.sys 驱动已安装且正常运行"
        )
    raise LenovoCtlError(f"{context}: Win32 错误码 {err}")


class EnergyDrvProtocol(Protocol):
    def ioctl(self, code: int, in_bytes: bytes = b"", out_size: int = 0) -> bytes: ...
    def ioctl_u32(self, code: int, in_bytes: bytes) -> int: ...


class EnergyDrvTransport:
    """Context manager holding a reusable Win32 handle to \\\\.\\EnergyDrv."""

    def __init__(self, path: str = ENERGYDRV_PATH) -> None:
        self.path = path
        self._handle: int | None = None

    def open(self) -> None:
        if self._handle is not None:
            return
        h = _kernel32.CreateFileW(
            self.path,
            GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        if not h or h == INVALID_HANDLE_VALUE:
            _raise_win32_error(f"打开 {self.path} 失败", ctypes.get_last_error())
        self._handle = h

    def close(self) -> None:
        if self._handle is not None:
            _kernel32.CloseHandle(self._handle)
            self._handle = None

    def __enter__(self) -> "EnergyDrvTransport":
        self.open()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def ioctl(self, code: int, in_bytes: bytes = b"", out_size: int = 0) -> bytes:
        if self._handle is None:
            self.open()
        in_buf = ctypes.create_string_buffer(in_bytes, len(in_bytes)) if in_bytes else None
        out_buf = ctypes.create_string_buffer(out_size) if out_size > 0 else None
        returned = wintypes.DWORD(0)
        ok = _kernel32.DeviceIoControl(
            self._handle,
            code,
            in_buf,
            len(in_bytes),
            out_buf,
            out_size,
            ctypes.byref(returned),
            None,
        )
        if not ok:
            _raise_win32_error(f"DeviceIoControl(0x{code:08X}) 失败", ctypes.get_last_error())
        return out_buf.raw[: returned.value] if out_buf is not None else b""

    def ioctl_u32(self, code: int, in_bytes: bytes) -> int:
        raw = self.ioctl(code, in_bytes, 4)
        if len(raw) < 4:
            raise LenovoCtlError(f"DeviceIoControl(0x{code:08X}) 返回长度不足: {len(raw)} 字节")
        return struct.unpack("<I", raw[:4])[0]
