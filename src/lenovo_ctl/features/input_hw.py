r"""Always-On USB, USB battery mode, FnLock, and keyboard backlight controller."""

from __future__ import annotations

import struct
import time
from typing import Callable

from ..exceptions import UnsupportedFeatureError
from ..models import AlsStatus, BacklightStatus, WriteResult
from ..transport.energydrv import (
    IOCTL_ENERGYDRV_ALSCONTROL,
    IOCTL_ENERGYDRV_KBLCCONTROL,
    IOCTL_ENERGYDRV_KBLRCONTROL,
    EnergyDrvProtocol,
)
from .verify import verified_write


class InputHardwareController:
    def __init__(
        self,
        drv: EnergyDrvProtocol,
        *,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._drv = drv
        self._sleep_fn = sleep_fn

    # --- Always-On USB & FnLock (0x831020E8) ---
    def als_status(self) -> AlsStatus:
        val = self._drv.ioctl_u32(IOCTL_ENERGYDRV_ALSCONTROL, b"\x02")
        return AlsStatus(
            raw=f"0x{val:08X}",
            always_on_usb=bool(val & 0x80),
            usb_battery_mode=bool(val & 0x8000),
            fnlock_supported=bool(val & 0x200),
            fnlock_enabled=bool(val & 0x400),
            prime_key=bool(val & 0x800),
        )

    def set_always_on_usb(self, enable: bool, *, verify: bool = True) -> WriteResult[AlsStatus]:
        cmd = b"\x0A" if enable else b"\x0B"
        return verified_write(
            label=f"关机 USB 供电->{'开启' if enable else '关闭'}",
            read_fn=self.als_status,
            write_fn=lambda: self._drv.ioctl(IOCTL_ENERGYDRV_ALSCONTROL, cmd, 4),
            predicate=lambda st: st.always_on_usb is enable,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )

    def set_usb_battery_mode(self, enable: bool, *, verify: bool = True) -> WriteResult[AlsStatus]:
        cmd = b"\x13" if enable else b"\x12"
        return verified_write(
            label=f"电池模式 USB 供电->{'开启' if enable else '关闭'}",
            read_fn=self.als_status,
            write_fn=lambda: self._drv.ioctl(IOCTL_ENERGYDRV_ALSCONTROL, cmd, 4),
            predicate=lambda st: st.usb_battery_mode is enable,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )

    def set_fnlock(self, enable: bool, *, verify: bool = True) -> WriteResult[AlsStatus]:
        current = self.als_status()
        if not current.fnlock_supported:
            raise UnsupportedFeatureError(f"当前设备不支持 FnLock 锁定 (raw={current.raw})")
        cmd = b"\x0F" if enable else b"\x0E"
        return verified_write(
            label=f"FnLock->{'开启' if enable else '关闭'}",
            read_fn=self.als_status,
            write_fn=lambda: self._drv.ioctl(IOCTL_ENERGYDRV_ALSCONTROL, cmd, 4),
            predicate=lambda st: st.fnlock_enabled is enable,
            before=current,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )

    # --- Keyboard backlight (0x83102144 / 0x83102154) ---
    def backlight_status(self) -> BacklightStatus:
        cap = self._drv.ioctl_u32(IOCTL_ENERGYDRV_KBLCCONTROL, struct.pack("<I", 0x01))
        supported = bool(cap & 1)
        levels = (cap >> 1) if supported else 0

        cur_raw = 0
        level: int | None = None
        auto_supported = False
        auto_enabled = False
        if levels in (1, 2, 3):
            query_cmd = (levels << 4) | 0x02  # 0x12 / 0x22 / 0x32
            cur_raw = self._drv.ioctl_u32(IOCTL_ENERGYDRV_KBLCCONTROL, struct.pack("<I", query_cmd))
            if cur_raw & 1:
                shifted = cur_raw >> 1
                level = shifted & 0x7FFF
                if levels == 3:
                    # Bit 16 (0x10000) indicates auto-mode capability on 3-level keyboards;
                    # level 3 is the auto backlight setting itself.
                    auto_supported = bool(cur_raw & 0x10000)
                    auto_enabled = auto_supported and (level == 3)

        res_cap = self._drv.ioctl_u32(IOCTL_ENERGYDRV_KBLRCONTROL, struct.pack("<I", 0x01))
        res_supported = bool((res_cap & 1) and (res_cap >> 1))
        res_raw = 0
        res_enabled = False
        if res_supported:
            res_raw = self._drv.ioctl_u32(IOCTL_ENERGYDRV_KBLRCONTROL, struct.pack("<I", 0x02))
            res_enabled = bool((res_raw & 1) and (res_raw >> 1))

        return BacklightStatus(
            supported=supported,
            levels=levels,
            cap_raw=f"0x{cap:08X}",
            cur_raw=f"0x{cur_raw:08X}",
            level=level,
            auto_supported=auto_supported,
            auto_enabled=auto_enabled,
            reserve_supported=res_supported,
            reserve_enabled=res_enabled,
            reserve_raw=f"0x{res_raw:08X}",
        )

    def set_backlight(self, level: int, *, verify: bool = True) -> WriteResult[BacklightStatus]:
        st = self.backlight_status()
        if not st.supported or st.levels not in (1, 2, 3):
            raise UnsupportedFeatureError(f"当前设备不支持键盘背光控制 (levels={st.levels})")
        if level < 0 or level > st.levels:
            raise ValueError(f"当前背光挡位范围为 0..{st.levels}，收到 {level}")
        if level == 3 and not st.auto_supported:
            raise UnsupportedFeatureError("当前设备不支持背光自动挡 (auto/3)")
        set_cmd = (level << 16) | (st.levels << 4) | 0x03  # (level<<16)|0x13/0x23/0x33

        def _check(after: BacklightStatus) -> bool:
            if level == 3:
                return after.auto_enabled
            return (after.level == level) and (not after.auto_enabled)

        return verified_write(
            label=f"键盘背光->{level}",
            read_fn=self.backlight_status,
            write_fn=lambda: self._drv.ioctl(IOCTL_ENERGYDRV_KBLCCONTROL, struct.pack("<I", set_cmd), 4),
            predicate=_check,
            before=st,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )

    def set_backlight_reserve(self, enable: bool, *, verify: bool = True) -> WriteResult[BacklightStatus]:
        st = self.backlight_status()
        if not st.reserve_supported:
            raise UnsupportedFeatureError("当前设备不支持键盘背光记忆/保留")
        cmd = ((1 if enable else 0) << 16) | 0x13
        return verified_write(
            label=f"背光记忆/保留->{'开启' if enable else '关闭'}",
            read_fn=self.backlight_status,
            write_fn=lambda: self._drv.ioctl(IOCTL_ENERGYDRV_KBLRCONTROL, struct.pack("<I", cmd), 4),
            predicate=lambda after: after.reserve_enabled is enable,
            before=st,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )
