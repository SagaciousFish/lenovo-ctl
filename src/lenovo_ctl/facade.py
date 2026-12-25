r"""Facade composing transports and domain feature controllers."""

from __future__ import annotations

from typing import Any

from .features import (
    BatteryController,
    FanController,
    InputHardwareController,
    SystemInfoController,
    ThermalController,
)
from .models import FullStatus
from .transport import EnergyDrvTransport, ScmTransport, WmiTransport


class LenovoController:
    """High-level entry point for scripts and the CLI."""

    def __init__(
        self,
        *,
        drv: Any = None,
        scm: Any = None,
        wmi: Any = None,
    ) -> None:
        self._owns_drv = drv is None
        self._owns_wmi = wmi is None
        self.drv = drv if drv is not None else EnergyDrvTransport()
        self.scm = scm if scm is not None else ScmTransport()
        self.wmi = wmi if wmi is not None else WmiTransport()

        self.fan = FanController(self.drv, self.wmi)
        self.battery = BatteryController(self.drv)
        self.input_hw = InputHardwareController(self.drv)
        self.thermal = ThermalController(self.scm)
        self.system_info = SystemInfoController(self.drv, self.wmi)

    def __enter__(self) -> "LenovoController":
        if self._owns_drv and hasattr(self.drv, "open"):
            self.drv.open()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._owns_wmi and hasattr(self.wmi, "close"):
            self.wmi.close()
        if self._owns_drv and hasattr(self.drv, "close"):
            self.drv.close()

    def full_status(self) -> FullStatus:
        fans = None
        fans_error = None
        try:
            fans = self.fan.fan_spec()
        except Exception as exc:
            fans_error = str(exc)

        panel = None
        panel_error = None
        try:
            panel = self.system_info.panel_spec()
        except Exception as exc:
            panel_error = str(exc)

        return FullStatus(
            dust_removal=self.fan.status(),
            battery_mode=self.battery.mode_status(),
            als_usb_fnlock=self.input_hw.als_status(),
            keyboard_backlight=self.input_hw.backlight_status(),
            thermal_mode=self.thermal.status(),
            system_power=self.battery.system_power(),
            battery_version=self.battery.version_info(),
            battery_gsbi=self.battery.gsbi_info(),
            fans=fans,
            internal_panel=panel,
            wmi_backend=self.system_info.wmi_backend,
            fans_error=fans_error,
            panel_error=panel_error,
        )
