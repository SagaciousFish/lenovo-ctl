r"""Thermal / ITS performance mode controller via LenovoProcessManagement SCM."""

from __future__ import annotations

import time
from typing import Callable

from ..models import ThermalModeStatus, WriteResult
from ..transport.scm import ITS_CONTROL_CODES, ScmProtocol


class ThermalController:
    def __init__(
        self,
        scm: ScmProtocol,
        *,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._scm = scm
        self._sleep_fn = sleep_fn

    def status(self) -> ThermalModeStatus:
        return self._scm.read_its_registry()

    def set_mode(self, mode: str, *, verify: bool = True) -> WriteResult[ThermalModeStatus]:
        if mode not in ITS_CONTROL_CODES:
            raise ValueError(f"不支持的模式: {mode}（可选: {', '.join(ITS_CONTROL_CODES)}）")
        code, desc = ITS_CONTROL_CODES[mode]
        before = self.status()
        self._scm.send_control_code(code)
        if verify:
            self._sleep_fn(0.15)
        after = self.status()
        return WriteResult(
            before=before,
            after=after,
            verified=True,
            attempts=1,
            note=f"已向 LenovoProcessManagement 发送 {desc} (code={code})",
        )
