r"""Win32 advapi32 SCM & registry transport for LenovoProcessManagement (ITS)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import winreg
from typing import Protocol

from ..exceptions import DriverNotFoundError, LenovoCtlError, PermissionDeniedError
from ..models import ThermalModeStatus

SC_MANAGER_CONNECT = 0x0001
SERVICE_QUERY_STATUS = 0x0004
SERVICE_USER_DEFINED_CONTROL = 0x0100

ITS_SERVICE_NAME = "LenovoProcessManagement"
ITS_REG_PATH = r"SYSTEM\CurrentControlSet\Services\LenovoProcessManagement\Performance\PowerSlider"
ITS_CONTROL_CODES: dict[str, tuple[int, str]] = {
    "quiet": (164, "安静/省电模式 (BSM, 0xA4)"),
    "auto": (163, "智能/均衡模式 (Intelligent, 0xA3)"),
    "performance": (165, "高性能/野兽模式 (EPM, 0xA5)"),
    "geek": (193, "极客自定义模式 (GeekCustomize, 0xC1)"),
}


class _SERVICE_STATUS(ctypes.Structure):
    _fields_ = [
        ("dwServiceType", wintypes.DWORD),
        ("dwCurrentState", wintypes.DWORD),
        ("dwControlsAccepted", wintypes.DWORD),
        ("dwWin32ExitCode", wintypes.DWORD),
        ("dwServiceSpecificExitCode", wintypes.DWORD),
        ("dwCheckPoint", wintypes.DWORD),
        ("dwWaitHint", wintypes.DWORD),
    ]


_advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
_advapi32.OpenSCManagerW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
_advapi32.OpenSCManagerW.restype = ctypes.c_void_p
_advapi32.OpenServiceW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.DWORD]
_advapi32.OpenServiceW.restype = ctypes.c_void_p
_advapi32.ControlService.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(_SERVICE_STATUS),
]
_advapi32.ControlService.restype = wintypes.BOOL
_advapi32.CloseServiceHandle.argtypes = [ctypes.c_void_p]
_advapi32.CloseServiceHandle.restype = wintypes.BOOL


def _raise_scm_error(context: str, err: int) -> None:
    if err == 5:
        raise PermissionDeniedError(f"{context}: 拒绝访问，请以管理员身份运行")
    if err in (1060, 1062):
        raise DriverNotFoundError(f"{context}: 服务 {ITS_SERVICE_NAME} 不存在或未运行 (Win32 {err})")
    raise LenovoCtlError(f"{context}: Win32 错误码 {err}")


class ScmProtocol(Protocol):
    def read_its_registry(self) -> ThermalModeStatus: ...
    def send_control_code(self, code: int) -> None: ...


class ScmTransport:
    def __init__(self, service_name: str = ITS_SERVICE_NAME, reg_path: str = ITS_REG_PATH) -> None:
        self.service_name = service_name
        self.reg_path = reg_path

    def read_its_registry(self) -> ThermalModeStatus:
        values: dict[str, int] = {}
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, self.reg_path, 0, winreg.KEY_READ) as key:
                for name in (
                    "ITS_CurrentSetting",
                    "ITS_CurrentSettingV",
                    "ITS_FanMode",
                    "PowerSlider",
                    "ITS_AutomaticModeSetting",
                ):
                    try:
                        val, _ = winreg.QueryValueEx(key, name)
                        values[name] = int(val)
                    except FileNotFoundError:
                        pass
        except OSError as exc:
            return ThermalModeStatus(registry_path=rf"HKLM\{self.reg_path}", error=str(exc))

        return ThermalModeStatus(
            registry_path=rf"HKLM\{self.reg_path}",
            its_current_setting=values.get("ITS_CurrentSetting"),
            its_current_setting_v=values.get("ITS_CurrentSettingV"),
            its_fan_mode=values.get("ITS_FanMode"),
            power_slider=values.get("PowerSlider"),
            its_automatic_mode_setting=values.get("ITS_AutomaticModeSetting"),
        )

    def send_control_code(self, code: int) -> None:
        scm = _advapi32.OpenSCManagerW(None, None, SC_MANAGER_CONNECT)
        if not scm:
            _raise_scm_error("打开服务管理器失败", ctypes.get_last_error())
        try:
            svc = _advapi32.OpenServiceW(
                scm,
                self.service_name,
                SERVICE_USER_DEFINED_CONTROL | SERVICE_QUERY_STATUS,
            )
            if not svc:
                _raise_scm_error(f"打开服务 {self.service_name} 失败", ctypes.get_last_error())
            try:
                st = _SERVICE_STATUS()
                if not _advapi32.ControlService(svc, code, ctypes.byref(st)):
                    _raise_scm_error(
                        f"发送控制码 {code} (0x{code:X}) 到 {self.service_name} 失败",
                        ctypes.get_last_error(),
                    )
            finally:
                _advapi32.CloseServiceHandle(svc)
        finally:
            _advapi32.CloseServiceHandle(scm)
