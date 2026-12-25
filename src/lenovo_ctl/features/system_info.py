r"""Firmware, panel, fan spec, and BIOS settings readout controller."""

from __future__ import annotations

from ..models import BiosSetting, FanSpec, PanelSpec
from ..transport.energydrv import IOCTL_ENERGYDRV_DEVINFO, EnergyDrvProtocol
from ..transport.wmi import WmiProtocol
import struct

BIOS_FILTER_KEYWORDS = (
    "AlwaysOnUSB",
    "ChargeInBatteryMode",
    "FlipToStart",
    "FoolProofFnCtrl",
    "FnAndCtrlKeySwap",
    "PowerOnWithACAttach",
    "GraphicsDevice",
    "SmartPower",
    "USBPort",
    "USBBoot",
    "Fan",
    "Thermal",
    "Power",
    "Battery",
    "Backlight",
)


class SystemInfoController:
    def __init__(self, drv: EnergyDrvProtocol, wmi: WmiProtocol) -> None:
        self._drv = drv
        self._wmi = wmi

    @property
    def wmi_backend(self) -> str:
        return self._wmi.backend

    def devinfo(self) -> str:
        val = self._drv.ioctl_u32(IOCTL_ENERGYDRV_DEVINFO, struct.pack("<I", 0))
        return f"0x{val:08X}"

    def fan_spec(self) -> FanSpec | None:
        return self._wmi.query_fans()

    def panel_spec(self) -> PanelSpec | None:
        return self._wmi.query_panel()

    def bios_settings(self, *, show_all: bool = False) -> list[BiosSetting]:
        items = self._wmi.query_bios()
        if show_all:
            return items
        return [
            it
            for it in items
            if any(kw.lower() in it.name.lower() for kw in BIOS_FILTER_KEYWORDS)
        ]
