r"""Battery conservation, rapid charge, GSBI telemetry, and version controller."""

from __future__ import annotations

import struct
import time
from typing import Callable

from ..exceptions import UnsupportedFeatureError
from ..models import (
    BatteryGsbiInfo,
    BatteryModeStatus,
    BatteryVersionInfo,
    SystemPowerInfo,
    WriteResult,
)
from ..transport.energydrv import (
    IOCTL_PMDRV_BATCONTROL,
    IOCTL_PMDRV_BATTERYINFOGSBI,
    IOCTL_PMDRV_BATTERYVERSION,
    EnergyDrvProtocol,
)
from ..transport.power import get_system_power_status
from .verify import verified_write


def _clean_ascii(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()


class BatteryController:
    def __init__(
        self,
        drv: EnergyDrvProtocol,
        *,
        power_fn: Callable[[], SystemPowerInfo | None] = get_system_power_status,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._drv = drv
        self._power_fn = power_fn
        self._sleep_fn = sleep_fn

    def mode_status(self) -> BatteryModeStatus:
        val = self._drv.ioctl_u32(IOCTL_PMDRV_BATCONTROL, b"\xFF")
        return BatteryModeStatus(
            raw=f"0x{val:08X}",
            conservation_supported=bool(((val >> 19) & 1) or ((val >> 17) & 1)),
            conservation_enabled=bool(val & 0x20),
            rapid_supported=bool((val >> 17) & 1),
            rapid_enabled=bool(val & 0x04),
        )

    def set_conservation(self, enable: bool, *, verify: bool = True) -> WriteResult[BatteryModeStatus]:
        current = self.mode_status()
        if not current.conservation_supported:
            raise UnsupportedFeatureError(f"当前设备不支持电池养护模式 (raw={current.raw})")
        cmd = b"\x03" if enable else b"\x05"
        return verified_write(
            label=f"电池养护模式->{'开启' if enable else '关闭'}",
            read_fn=self.mode_status,
            write_fn=lambda: self._drv.ioctl(IOCTL_PMDRV_BATCONTROL, cmd, 4),
            predicate=lambda st: st.conservation_enabled is enable,
            before=current,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )

    def set_rapid_charge(self, enable: bool, *, verify: bool = True) -> WriteResult[BatteryModeStatus]:
        current = self.mode_status()
        if not current.rapid_supported:
            raise UnsupportedFeatureError(f"当前设备不支持快速充电 (raw={current.raw})")
        cmd = b"\x07" if enable else b"\x08"
        return verified_write(
            label=f"快速充电->{'开启' if enable else '关闭'}",
            read_fn=self.mode_status,
            write_fn=lambda: self._drv.ioctl(IOCTL_PMDRV_BATCONTROL, cmd, 4),
            predicate=lambda st: st.rapid_enabled is enable,
            before=current,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )

    def version_info(self) -> BatteryVersionInfo:
        raw = self._drv.ioctl(IOCTL_PMDRV_BATTERYVERSION, struct.pack("<I", 0), 64)
        cycle_count = struct.unpack_from("<H", raw, 0)[0] if len(raw) >= 2 else None
        return BatteryVersionInfo(raw_hex=raw.hex(), length=len(raw), cycle_count=cycle_count)

    def gsbi_info(self) -> BatteryGsbiInfo:
        raw = self._drv.ioctl(IOCTL_PMDRV_BATTERYINFOGSBI, struct.pack("<I", 1), 128)
        if len(raw) < 0x30:
            return BatteryGsbiInfo(raw_len=len(raw), raw_hex=raw.hex())
        design_cap = struct.unpack_from("<H", raw, 0x00)[0] * 10
        full_cap = struct.unpack_from("<H", raw, 0x02)[0] * 10
        rem_cap = struct.unpack_from("<H", raw, 0x04)[0] * 10
        voltage_mv = struct.unpack_from("<H", raw, 0x0A)[0]
        current_ma = struct.unpack_from("<h", raw, 0x0C)[0]
        temp_dk = struct.unpack_from("<H", raw, 0x0E)[0]
        design_v_mv = struct.unpack_from("<H", raw, 0x14)[0]
        chem = _clean_ascii(raw[0x16:0x19])
        model = _clean_ascii(raw[0x20:0x28])
        manufacturer = _clean_ascii(raw[0x28:0x2C])
        code = _clean_ascii(raw[0x2C:0x34])
        health = round((full_cap / design_cap) * 100.0, 1) if design_cap > 0 else None
        wear = round((1.0 - full_cap / design_cap) * 100.0, 1) if design_cap > 0 else None
        return BatteryGsbiInfo(
            raw_len=len(raw),
            raw_hex=raw.hex(),
            model=model,
            manufacturer=manufacturer,
            code=code,
            chemistry=chem,
            design_capacity_mwh=design_cap,
            full_charge_capacity_mwh=full_cap,
            remaining_capacity_mwh=rem_cap,
            health_pct=health,
            wear_pct=wear,
            voltage_mv=voltage_mv,
            design_voltage_mv=design_v_mv,
            current_ma=current_ma,
            power_w=round(abs(current_ma) * voltage_mv / 1_000_000.0, 2),
            temp_c=round(temp_dk / 10.0 - 273.15, 1) if temp_dk > 0 else None,
        )

    def system_power(self) -> SystemPowerInfo | None:
        return self._power_fn()
