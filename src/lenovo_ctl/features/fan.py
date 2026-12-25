r"""Fan dust removal & WMI fan specification controller."""

from __future__ import annotations

import struct
from typing import Callable
import time

from ..exceptions import UnsupportedFeatureError
from ..models import DustStatus, FanSpec, WriteResult
from ..transport.energydrv import (
    IOCTL_ENERGYDRV_CONTROL,
    IOCTL_ENERGYDRV_INFO,
    EnergyDrvProtocol,
)
from ..transport.wmi import WmiProtocol
from .verify import verified_write


class FanController:
    def __init__(
        self,
        drv: EnergyDrvProtocol,
        wmi: WmiProtocol,
        *,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._drv = drv
        self._wmi = wmi
        self._sleep_fn = sleep_fn

    def status(self) -> DustStatus:
        val = self._drv.ioctl_u32(IOCTL_ENERGYDRV_INFO, struct.pack("<I", 0x0E))
        return DustStatus(
            raw=f"0x{val:08X}",
            supported=bool(val & 0x1),
            running=bool(val & 0x2),
        )

    def set_dust_removal(self, enable: bool, *, verify: bool = True) -> WriteResult[DustStatus]:
        current = self.status()
        if not current.supported:
            raise UnsupportedFeatureError(f"当前设备不支持强力风扇清灰 (raw={current.raw})")
        payload = struct.pack("<3I", 6, 1, 1 if enable else 0)
        return verified_write(
            label=f"风扇清灰->{'开启' if enable else '停止'}",
            read_fn=self.status,
            write_fn=lambda: self._drv.ioctl(IOCTL_ENERGYDRV_CONTROL, payload, 0),
            predicate=lambda st: st.running is enable,
            before=current,
            verify=verify,
            sleep_fn=self._sleep_fn,
        )

    def fan_spec(self) -> FanSpec | None:
        return self._wmi.query_fans()
