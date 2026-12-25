r"""Offline unit tests for lenovo_ctl feature controllers using fake transports."""

from __future__ import annotations

import struct
import unittest

from lenovo_ctl.exceptions import UnsupportedFeatureError, VerificationError
from lenovo_ctl.facade import LenovoController
from lenovo_ctl.models import BiosSetting, FanSpec, PanelSpec, SystemPowerInfo, ThermalModeStatus
from lenovo_ctl.transport.energydrv import (
    IOCTL_ENERGYDRV_ALSCONTROL,
    IOCTL_ENERGYDRV_CONTROL,
    IOCTL_ENERGYDRV_DEVINFO,
    IOCTL_ENERGYDRV_INFO,
    IOCTL_ENERGYDRV_KBLCCONTROL,
    IOCTL_ENERGYDRV_KBLRCONTROL,
    IOCTL_PMDRV_BATCONTROL,
    IOCTL_PMDRV_BATTERYINFOGSBI,
    IOCTL_PMDRV_BATTERYVERSION,
)


def _make_gsbi_bytes() -> bytes:
    buf = bytearray(83)
    struct.pack_into("<H", buf, 0x00, 8500)   # design 85000 mWh
    struct.pack_into("<H", buf, 0x02, 7774)   # full 77740 mWh
    struct.pack_into("<H", buf, 0x04, 6678)   # rem 66780 mWh
    struct.pack_into("<H", buf, 0x0A, 17706)  # voltage mV
    struct.pack_into("<h", buf, 0x0C, 2000)   # current mA
    struct.pack_into("<H", buf, 0x0E, 3120)   # 312.0 K -> 38.9 C
    struct.pack_into("<H", buf, 0x14, 15600)  # design voltage mV
    buf[0x16:0x19] = b"LiP"
    buf[0x20:0x28] = b"TESTBAT1"
    buf[0x28:0x2C] = b"MOCK"
    buf[0x2C:0x30] = b"9999"
    return bytes(buf)


class FakeEnergyDrv:
    def __init__(self) -> None:
        self.dust_val = 0x00000085  # supported, not running
        self.bat_val = 0x00A60205   # conservation off, rapid on
        self.als_val = 0x00004EC0   # usb on, usb-bat off, fnlock supported+on
        self.kbl_cap = 0x00000007   # 3 levels
        self.kbl_cur = 0x00010007   # auto supported + enabled
        self.kblr_cap = 0x00000003  # reserve supported
        self.kblr_cur = 0x00000001  # reserve off
        self.ignore_writes = False
        self.calls: list[tuple[int, bytes]] = []
        self.delayed_dust_reads = 0
        self._dust_wrote = False

    def ioctl(self, code: int, in_bytes: bytes = b"", out_size: int = 0) -> bytes:
        self.calls.append((code, in_bytes))
        if code == IOCTL_ENERGYDRV_INFO:
            if in_bytes == struct.pack("<I", 0x0E):
                if self._dust_wrote and self.delayed_dust_reads > 0:
                    self.delayed_dust_reads -= 1
                    return struct.pack("<I", 0x00000085)
                return struct.pack("<I", self.dust_val)
        elif code == IOCTL_ENERGYDRV_CONTROL:
            self._dust_wrote = True
            if not self.ignore_writes and len(in_bytes) == 12:
                ct, ln, val = struct.unpack("<3I", in_bytes)
                if ct == 6 and ln == 1:
                    if val:
                        self.dust_val |= 0x2
                    else:
                        self.dust_val &= ~0x2
            return b""
        elif code == IOCTL_PMDRV_BATCONTROL:
            if in_bytes == b"\xFF":
                return struct.pack("<I", self.bat_val)
            if not self.ignore_writes:
                if in_bytes == b"\x03":
                    self.bat_val |= 0x20
                elif in_bytes == b"\x05":
                    self.bat_val &= ~0x20
                elif in_bytes == b"\x07":
                    self.bat_val |= 0x04
                elif in_bytes == b"\x08":
                    self.bat_val &= ~0x04
            return struct.pack("<I", 0)
        elif code == IOCTL_ENERGYDRV_ALSCONTROL:
            if in_bytes == b"\x02":
                return struct.pack("<I", self.als_val)
            if not self.ignore_writes:
                if in_bytes == b"\x0A":
                    self.als_val |= 0x80
                elif in_bytes == b"\x0B":
                    self.als_val &= ~0x80
                elif in_bytes == b"\x13":
                    self.als_val |= 0x8000
                elif in_bytes == b"\x12":
                    self.als_val &= ~0x8000
                elif in_bytes == b"\x0F":
                    self.als_val |= 0x400
                elif in_bytes == b"\x0E":
                    self.als_val &= ~0x400
            return struct.pack("<I", 0)
        elif code == IOCTL_ENERGYDRV_KBLCCONTROL:
            cmd = struct.unpack("<I", in_bytes)[0]
            if cmd == 0x01:
                return struct.pack("<I", self.kbl_cap)
            if cmd == 0x32:
                return struct.pack("<I", self.kbl_cur)
            if not self.ignore_writes and (cmd & 0xFFFF) == 0x33:
                lv = cmd >> 16
                if lv == 3:
                    self.kbl_cur = 0x00010007
                else:
                    self.kbl_cur = 0x00010001 | (lv << 1)
            return struct.pack("<I", 0)
        elif code == IOCTL_ENERGYDRV_KBLRCONTROL:
            cmd = struct.unpack("<I", in_bytes)[0]
            if cmd == 0x01:
                return struct.pack("<I", self.kblr_cap)
            if cmd == 0x02:
                return struct.pack("<I", self.kblr_cur)
            if not self.ignore_writes and (cmd & 0xFFFF) == 0x13:
                val = cmd >> 16
                self.kblr_cur = 0x00000001 | (val << 1)
            return struct.pack("<I", 0)
        elif code == IOCTL_ENERGYDRV_DEVINFO:
            return struct.pack("<I", 0xFD0D0014)
        elif code == IOCTL_PMDRV_BATTERYVERSION:
            return struct.pack("<H", 122) + b"\x00" * 18
        elif code == IOCTL_PMDRV_BATTERYINFOGSBI:
            return _make_gsbi_bytes()
        raise AssertionError(f"Unexpected IOCTL: 0x{code:08X} in={in_bytes.hex()}")

    def ioctl_u32(self, code: int, in_bytes: bytes) -> int:
        return struct.unpack("<I", self.ioctl(code, in_bytes, 4))[0]


class FakeScm:
    def __init__(self) -> None:
        self.mode_val = 3
        self.sent_codes: list[int] = []

    def read_its_registry(self) -> ThermalModeStatus:
        return ThermalModeStatus(
            registry_path=r"HKLM\FAKE",
            its_current_setting=self.mode_val,
            its_fan_mode=4,
            power_slider=4,
        )

    def send_control_code(self, code: int) -> None:
        self.sent_codes.append(code)
        self.mode_val = code


class FakeWmi:
    @property
    def backend(self) -> str:
        return "fake"

    def query_fans(self) -> FanSpec:
        return FanSpec(num_of_fans=2, fan_id=[1, 2], fan_min_speed=[1700, 1200], fan_max_speed=[4300, 4600])

    def query_panel(self) -> PanelSpec:
        return PanelSpec(default_refresh_rate=60, minimum_refresh_rate=60, maximum_refresh_rate=165, mode=1, internal_panel_hw_id=123)

    def query_bios(self) -> list[BiosSetting]:
        return [
            BiosSetting("AlwaysOnUSB", "Enable"),
            BiosSetting("ChargeInBatteryMode", "Disable"),
            BiosSetting("UnrelatedSetting", "On"),
        ]


class LenovoCtlTests(unittest.TestCase):
    def _make_ctl(self) -> tuple[LenovoController, FakeEnergyDrv, FakeScm, FakeWmi]:
        drv, scm, wmi = FakeEnergyDrv(), FakeScm(), FakeWmi()
        ctl = LenovoController(drv=drv, scm=scm, wmi=wmi)
        ctl.fan._sleep_fn = lambda _: None
        ctl.battery._sleep_fn = lambda _: None
        ctl.input_hw._sleep_fn = lambda _: None
        ctl.thermal._sleep_fn = lambda _: None
        ctl.battery._power_fn = lambda: SystemPowerInfo(
            ac_online=True, ac_status="ac", charge_pct=87, battery_flag=9, charging=True, energy_saver=False
        )
        return ctl, drv, scm, wmi

    def test_dust_verified_write_with_delayed_readback(self) -> None:
        ctl, drv, _, _ = self._make_ctl()
        drv.delayed_dust_reads = 2
        res = ctl.fan.set_dust_removal(True)
        self.assertTrue(res.verified)
        self.assertFalse(res.before.running)
        self.assertTrue(res.after.running)
        self.assertEqual(res.attempts, 3)

    def test_dust_write_verification_failure_raises(self) -> None:
        ctl, drv, _, _ = self._make_ctl()
        drv.ignore_writes = True
        with self.assertRaises(VerificationError) as ctx:
            ctl.fan.set_dust_removal(True)
        self.assertEqual(ctx.exception.attempts, 10)
        self.assertFalse(ctx.exception.after.running)

    def test_dust_no_verify_skips_retry(self) -> None:
        ctl, drv, _, _ = self._make_ctl()
        drv.ignore_writes = True
        res = ctl.fan.set_dust_removal(True, verify=False)
        self.assertFalse(res.verified)
        self.assertEqual(res.attempts, 1)

    def test_dust_unsupported_raises_before_write(self) -> None:
        ctl, drv, _, _ = self._make_ctl()
        drv.dust_val = 0x00000084  # bit0 = 0
        with self.assertRaises(UnsupportedFeatureError):
            ctl.fan.set_dust_removal(True)
        self.assertFalse(any(c == IOCTL_ENERGYDRV_CONTROL for c, _ in drv.calls))

    def test_battery_modes_and_gsbi(self) -> None:
        ctl, _, _, _ = self._make_ctl()
        res_c = ctl.battery.set_conservation(True)
        self.assertTrue(res_c.verified)
        self.assertTrue(res_c.after.conservation_enabled)
        res_r = ctl.battery.set_rapid_charge(False)
        self.assertTrue(res_r.verified)
        self.assertFalse(res_r.after.rapid_enabled)

        bg = ctl.battery.gsbi_info()
        self.assertEqual(bg.model, "TESTBAT1")
        self.assertEqual(bg.manufacturer, "MOCK")
        self.assertEqual(bg.chemistry, "LiP")
        self.assertEqual(bg.design_capacity_mwh, 85000)
        self.assertEqual(bg.full_charge_capacity_mwh, 77740)
        self.assertEqual(bg.voltage_mv, 17706)
        self.assertEqual(bg.temp_c, 38.9)

    def test_input_usb_fnlock_and_backlight(self) -> None:
        ctl, _, _, _ = self._make_ctl()
        self.assertFalse(ctl.input_hw.set_always_on_usb(False).after.always_on_usb)
        self.assertTrue(ctl.input_hw.set_usb_battery_mode(True).after.usb_battery_mode)
        self.assertFalse(ctl.input_hw.set_fnlock(False).after.fnlock_enabled)

        r1 = ctl.input_hw.set_backlight(1)
        self.assertTrue(r1.verified)
        self.assertEqual(r1.after.level, 1)
        self.assertFalse(r1.after.auto_enabled)

        r3 = ctl.input_hw.set_backlight(3)
        self.assertTrue(r3.verified)
        self.assertTrue(r3.after.auto_enabled)

        rr = ctl.input_hw.set_backlight_reserve(True)
        self.assertTrue(rr.verified)
        self.assertTrue(rr.after.reserve_enabled)

    def test_thermal_and_bios_filter(self) -> None:
        ctl, _, scm, _ = self._make_ctl()
        res = ctl.thermal.set_mode("quiet")
        self.assertEqual(scm.sent_codes, [164])
        self.assertEqual(res.after.its_current_setting, 164)

        filtered = ctl.system_info.bios_settings(show_all=False)
        self.assertEqual([x.name for x in filtered], ["AlwaysOnUSB", "ChargeInBatteryMode"])
        self.assertEqual(len(ctl.system_info.bios_settings(show_all=True)), 3)

    def test_full_status_to_dict(self) -> None:
        ctl, _, _, _ = self._make_ctl()
        st = ctl.full_status()
        d = st.to_dict()
        self.assertEqual(d["wmi_backend"], "fake")
        self.assertEqual(d["fans"]["num_of_fans"], 2)
        self.assertEqual(d["battery_gsbi"]["model"], "TESTBAT1")


if __name__ == "__main__":
    unittest.main()
