r"""In-process COM WMI transport (pywin32) with PowerShell fallback."""

from __future__ import annotations

import json
import subprocess
from typing import Any, Protocol

from ..models import BiosSetting, FanSpec, PanelSpec

try:
    import pythoncom  # type: ignore[import-untyped]
    import win32com.client  # type: ignore[import-untyped]

    _HAS_PYWIN32 = True
except ImportError:
    pythoncom = None
    win32com = None
    _HAS_PYWIN32 = False

RPC_E_CHANGED_MODE = -2147417850  # 0x80010106


def _to_int_list(val: Any) -> list[int]:
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        return [int(x) for x in val]
    return [int(val)]


def _to_int_or_none(val: Any) -> int | None:
    return None if val is None else int(val)


def _run_ps_json(script: str) -> Any:
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"PowerShell 退出码 {proc.returncode}")
    out = proc.stdout.strip()
    return json.loads(out) if out else None


class WmiProtocol(Protocol):
    @property
    def backend(self) -> str: ...
    def query_fans(self) -> FanSpec | None: ...
    def query_panel(self) -> PanelSpec | None: ...
    def query_bios(self) -> list[BiosSetting]: ...


class WmiTransport:
    """Reuses a single root/WMI COM connection across queries."""

    def __init__(self, *, force_powershell: bool = False) -> None:
        self._force_powershell = force_powershell
        self._wmi: Any = None
        self._com_initialized = False

    @property
    def backend(self) -> str:
        if not self._force_powershell and _HAS_PYWIN32:
            return "com"
        return "powershell"

    def _ensure_com(self) -> Any:
        if self._wmi is not None:
            return self._wmi
        try:
            pythoncom.CoInitialize()
            self._com_initialized = True
        except Exception as exc:
            hresult = getattr(exc, "hresult", None)
            if hresult != RPC_E_CHANGED_MODE:
                raise
        self._wmi = win32com.client.GetObject("winmgmts://./root/WMI")
        return self._wmi

    def close(self) -> None:
        self._wmi = None
        if self._com_initialized and pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            finally:
                self._com_initialized = False

    def __enter__(self) -> "WmiTransport":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _com_instances(self, class_name: str) -> list[Any]:
        svc = self._ensure_com()
        return list(svc.ExecQuery(f"SELECT * FROM {class_name}"))

    def query_fans(self) -> FanSpec | None:
        if self.backend == "com":
            items = self._com_instances("LENOVO_FAN_TEST_DATA")
            if not items:
                return None
            obj = items[0]
            return FanSpec(
                num_of_fans=int(obj.NumOfFans),
                fan_id=_to_int_list(obj.FanId),
                fan_min_speed=_to_int_list(obj.FanMinSpeed),
                fan_max_speed=_to_int_list(obj.FanMaxSpeed),
            )
        data = _run_ps_json(
            "Get-CimInstance -Namespace root/WMI -ClassName LENOVO_FAN_TEST_DATA -ErrorAction Stop "
            "| Select-Object NumOfFans,FanId,FanMinSpeed,FanMaxSpeed | ConvertTo-Json -Compress"
        )
        if not isinstance(data, dict):
            return None
        return FanSpec(
            num_of_fans=int(data["NumOfFans"]),
            fan_id=_to_int_list(data.get("FanId")),
            fan_min_speed=_to_int_list(data.get("FanMinSpeed")),
            fan_max_speed=_to_int_list(data.get("FanMaxSpeed")),
        )

    def query_panel(self) -> PanelSpec | None:
        if self.backend == "com":
            items = self._com_instances("LENOVO_INTERNAL_PANEL_REFRESH_RATE_DATA")
            if not items:
                return None
            obj = items[0]
            return PanelSpec(
                default_refresh_rate=int(obj.DefaultRefreshRate),
                minimum_refresh_rate=int(obj.MinimumRefreshRate),
                maximum_refresh_rate=int(obj.MaximumRefreshRate),
                mode=_to_int_or_none(getattr(obj, "Mode", None)),
                internal_panel_hw_id=_to_int_or_none(getattr(obj, "InternalPanelHwID", None)),
            )
        data = _run_ps_json(
            "Get-CimInstance -Namespace root/WMI -ClassName LENOVO_INTERNAL_PANEL_REFRESH_RATE_DATA -ErrorAction Stop "
            "| Select-Object DefaultRefreshRate,MinimumRefreshRate,MaximumRefreshRate,Mode,InternalPanelHwID "
            "| ConvertTo-Json -Compress"
        )
        if not isinstance(data, dict):
            return None
        return PanelSpec(
            default_refresh_rate=int(data["DefaultRefreshRate"]),
            minimum_refresh_rate=int(data["MinimumRefreshRate"]),
            maximum_refresh_rate=int(data["MaximumRefreshRate"]),
            mode=_to_int_or_none(data.get("Mode")),
            internal_panel_hw_id=_to_int_or_none(data.get("InternalPanelHwID")),
        )

    def query_bios(self) -> list[BiosSetting]:
        raw_settings: list[str] = []
        if self.backend == "com":
            for obj in self._com_instances("Lenovo_BiosSetting"):
                cur = getattr(obj, "CurrentSetting", None)
                if cur:
                    raw_settings.append(str(cur))
        else:
            data = _run_ps_json(
                "Get-CimInstance -Namespace root/WMI -ClassName Lenovo_BiosSetting -ErrorAction Stop "
                "| Select-Object -ExpandProperty CurrentSetting | ConvertTo-Json -Compress"
            )
            if isinstance(data, str):
                raw_settings = [data]
            elif isinstance(data, list):
                raw_settings = [str(x) for x in data if x]

        result: list[BiosSetting] = []
        for entry in raw_settings:
            if "," not in entry:
                continue
            name, value = entry.split(",", 1)
            result.append(BiosSetting(name=name, value=value))
        return result
