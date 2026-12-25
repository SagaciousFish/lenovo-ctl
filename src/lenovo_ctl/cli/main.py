r"""argparse CLI entry point for lenovo-ctl."""

from __future__ import annotations

import argparse
import json
import struct
import sys

from ..exceptions import LenovoCtlError
from ..facade import LenovoController
from .formatters import (
    backlight_label,
    format_battery_details,
    format_bios_settings,
    format_full_status,
    format_hardware,
    format_thermal_status,
    format_verify_suffix,
    yn,
)


def _add_no_verify(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--no-verify", action="store_true", help="跳过写后状态轮询校验")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lenovo-ctl",
        description=r"联想 ThinkBook / IdeaPad EC 与硬件控制工具 (\\.\EnergyDrv + LenovoProcessManagement + WMI)",
    )
    sub = p.add_subparsers(dest="command")

    sp_status = sub.add_parser("status", help="显示全部硬件/EC 状态概览（默认命令）")
    sp_status.add_argument("--json", action="store_true", help="以 JSON 格式输出")

    # Backward-compatible shortcuts for fan dust removal
    sp_start = sub.add_parser("start", help="快捷键：等同于 dust start")
    _add_no_verify(sp_start)
    sp_stop = sub.add_parser("stop", help="快捷键：等同于 dust stop")
    _add_no_verify(sp_stop)

    sp_dust = sub.add_parser("dust", help="强力风扇清灰")
    sp_dust.add_argument("action", choices=["status", "start", "stop"], nargs="?", default="status")
    _add_no_verify(sp_dust)

    sp_cons = sub.add_parser("conservation", help="电池养护模式（充电上限保护）")
    sp_cons.add_argument("action", choices=["status", "on", "off"], nargs="?", default="status")
    _add_no_verify(sp_cons)

    sp_rapid = sub.add_parser("rapid", help="快速充电开关")
    sp_rapid.add_argument("action", choices=["status", "on", "off"], nargs="?", default="status")
    _add_no_verify(sp_rapid)

    sp_usb = sub.add_parser("usb", help="关机 USB 供电 (Always-On USB)")
    sp_usb.add_argument("action", choices=["status", "on", "off"], nargs="?", default="status")
    _add_no_verify(sp_usb)

    sp_usbb = sub.add_parser("usb-battery", help="仅电池模式下允许 USB 关机供电")
    sp_usbb.add_argument("action", choices=["status", "on", "off"], nargs="?", default="status")
    _add_no_verify(sp_usbb)

    sp_fn = sub.add_parser("fnlock", help="Fn 键锁定开关")
    sp_fn.add_argument("action", choices=["status", "on", "off"], nargs="?", default="status")
    _add_no_verify(sp_fn)

    sp_kbl = sub.add_parser("backlight", help="键盘背光控制")
    sp_kbl.add_argument(
        "action",
        choices=["status", "0", "1", "2", "3", "off", "low", "high", "auto"],
        nargs="?",
        default="status",
    )
    _add_no_verify(sp_kbl)

    sp_kblr = sub.add_parser("backlight-reserve", help="键盘背光记忆/保留开关")
    sp_kblr.add_argument("action", choices=["status", "on", "off"], nargs="?", default="status")
    _add_no_verify(sp_kblr)

    sp_mode = sub.add_parser("mode", help="性能/散热模式 (LenovoProcessManagement ITS)")
    sp_mode.add_argument(
        "action",
        choices=["status", "quiet", "auto", "performance", "geek"],
        nargs="?",
        default="status",
    )
    _add_no_verify(sp_mode)

    sub.add_parser("battery", help="显示详细电池 GSBI 信息与充放电状态")
    sub.add_parser("hardware", help="显示风扇转速范围、内屏刷新率与 EnergyDrv 固件信息")

    sp_bios = sub.add_parser("bios", help="读取 Lenovo_BiosSetting（WMI 只读）")
    sp_bios.add_argument("--all", action="store_true", help="显示全部 BIOS 项（默认仅显示电源/USB/键盘相关项）")

    sp_raw = sub.add_parser("raw", help=r"发送自定义原始 IOCTL 到 \\.\EnergyDrv")
    sp_raw.add_argument("ioctl", help="IOCTL 控制码（十六进制，如 0x831020C4）")
    sp_raw.add_argument("in_hex", nargs="?", default="", help="输入缓冲十六进制字节（如 0e000000）")
    sp_raw.add_argument("--out-size", type=int, default=64, help="输出缓冲区字节数（默认 64）")

    return p


def _dispatch(args: argparse.Namespace) -> int:
    cmd = args.command or "status"
    verify = not getattr(args, "no_verify", False)

    # Backward-compatible shortcuts
    if cmd in ("start", "stop"):
        action = cmd
        cmd = "dust"
    else:
        action = getattr(args, "action", "status")

    # Commands that do not require an EnergyDrv handle
    if cmd == "bios":
        ctl = LenovoController(drv=False)
        try:
            items = ctl.system_info.bios_settings(show_all=args.all)
            if not items:
                print("未读取到 Lenovo_BiosSetting 数据")
                return 1
            print(format_bios_settings(items, ctl.system_info.wmi_backend))
            return 0
        finally:
            if hasattr(ctl.wmi, "close"):
                ctl.wmi.close()

    if cmd == "mode":
        ctl = LenovoController(drv=False, wmi=False)
        if action == "status":
            st = ctl.thermal.status()
            print(format_thermal_status(st))
            return 1 if st.error is not None else 0
        res = ctl.thermal.set_mode(action, verify=verify)
        print(
            f"{res.note} | ITS_CurrentSetting: "
            f"{res.before.its_current_setting} -> {res.after.its_current_setting}"
        )
        return 0

    with LenovoController() as ctl:
        if cmd == "status":
            data = ctl.full_status()
            if getattr(args, "json", False):
                print(json.dumps(data.to_dict(), ensure_ascii=False, indent=2))
            else:
                print(format_full_status(data))
            return 0

        if cmd == "dust":
            if action == "status":
                st = ctl.fan.status()
                print(f"uRet={st.raw} | 支持清灰={st.supported} | 正在清灰={st.running}")
            else:
                enable = action == "start"
                res = ctl.fan.set_dust_removal(enable, verify=verify)
                print(
                    f"强力风扇清灰: {'开启' if enable else '停止'} "
                    f"({res.before.raw} -> {res.after.raw}) {format_verify_suffix(res)}"
                )
            return 0

        if cmd == "conservation":
            if action == "status":
                st = ctl.battery.mode_status()
                print(f"电池养护模式: {yn(st.conservation_enabled)} (支持={st.conservation_supported}, raw={st.raw})")
            else:
                enable = action == "on"
                res = ctl.battery.set_conservation(enable, verify=verify)
                print(
                    f"电池养护模式: {yn(res.before.conservation_enabled)} -> {yn(res.after.conservation_enabled)} "
                    f"{format_verify_suffix(res)}"
                )
            return 0

        if cmd == "rapid":
            if action == "status":
                st = ctl.battery.mode_status()
                print(f"快速充电: {yn(st.rapid_enabled)} (支持={st.rapid_supported}, raw={st.raw})")
            else:
                enable = action == "on"
                res = ctl.battery.set_rapid_charge(enable, verify=verify)
                print(
                    f"快速充电: {yn(res.before.rapid_enabled)} -> {yn(res.after.rapid_enabled)} "
                    f"{format_verify_suffix(res)}"
                )
            return 0

        if cmd == "usb":
            if action == "status":
                st = ctl.input_hw.als_status()
                print(f"关机 USB 供电 (Always-On USB): {yn(st.always_on_usb)} (raw={st.raw})")
            else:
                enable = action == "on"
                res = ctl.input_hw.set_always_on_usb(enable, verify=verify)
                print(
                    f"关机 USB 供电: {yn(res.before.always_on_usb)} -> {yn(res.after.always_on_usb)} "
                    f"{format_verify_suffix(res)}"
                )
            return 0

        if cmd == "usb-battery":
            if action == "status":
                st = ctl.input_hw.als_status()
                print(f"电池模式 USB 关机供电: {yn(st.usb_battery_mode)} (raw={st.raw})")
            else:
                enable = action == "on"
                res = ctl.input_hw.set_usb_battery_mode(enable, verify=verify)
                print(
                    f"电池模式 USB 关机供电: {yn(res.before.usb_battery_mode)} -> {yn(res.after.usb_battery_mode)} "
                    f"{format_verify_suffix(res)}"
                )
            return 0

        if cmd == "fnlock":
            if action == "status":
                st = ctl.input_hw.als_status()
                print(f"FnLock 锁定: {yn(st.fnlock_enabled)} (支持={st.fnlock_supported}, raw={st.raw})")
            else:
                enable = action == "on"
                res = ctl.input_hw.set_fnlock(enable, verify=verify)
                print(
                    f"FnLock 锁定: {yn(res.before.fnlock_enabled)} -> {yn(res.after.fnlock_enabled)} "
                    f"{format_verify_suffix(res)}"
                )
            return 0

        if cmd == "backlight":
            if action == "status":
                st = ctl.input_hw.backlight_status()
                print(
                    f"键盘背光: {backlight_label(st)} | 挡位数={st.levels} | "
                    f"自动挡支持={st.auto_supported} (cap={st.cap_raw}, cur={st.cur_raw})"
                )
            else:
                lv_map = {"off": 0, "low": 1, "high": 2, "auto": 3}
                lv = lv_map[action] if action in lv_map else int(action)
                res = ctl.input_hw.set_backlight(lv, verify=verify)
                print(
                    f"键盘背光: {backlight_label(res.before)} -> {backlight_label(res.after)} "
                    f"{format_verify_suffix(res)}"
                )
            return 0

        if cmd == "backlight-reserve":
            if action == "status":
                st = ctl.input_hw.backlight_status()
                print(
                    f"背光记忆/保留: {yn(st.reserve_enabled)} (支持={st.reserve_supported}, raw={st.reserve_raw})"
                )
            else:
                enable = action == "on"
                res = ctl.input_hw.set_backlight_reserve(enable, verify=verify)
                print(
                    f"背光记忆/保留: {yn(res.before.reserve_enabled)} -> {yn(res.after.reserve_enabled)} "
                    f"{format_verify_suffix(res)}"
                )
            return 0

        if cmd == "battery":
            bg = ctl.battery.gsbi_info()
            bv = ctl.battery.version_info()
            bm = ctl.battery.mode_status()
            sp = ctl.battery.system_power()
            print(
                format_battery_details(
                    bg,
                    bv,
                    bm.raw,
                    bm.conservation_enabled,
                    bm.rapid_enabled,
                    sp,
                )
            )
            return 0

        if cmd == "hardware":
            devinfo = ctl.system_info.devinfo()
            bv = ctl.battery.version_info()
            fans = ctl.system_info.fan_spec()
            panel = ctl.system_info.panel_spec()
            print(format_hardware(devinfo, bv, fans, panel, ctl.system_info.wmi_backend))
            return 0

        if cmd == "raw":
            code = int(args.ioctl, 16) if args.ioctl.lower().startswith("0x") else int(args.ioctl, 0)
            in_hex = args.in_hex.replace(" ", "").replace("-", "")
            in_bytes = bytes.fromhex(in_hex) if in_hex else b""
            out = ctl.drv.ioctl(code, in_bytes, args.out_size)
            print(f"IOCTL=0x{code:08X} | in={len(in_bytes)}B | out={len(out)}B")
            if len(out) >= 4:
                print(f"  u32 LE = 0x{struct.unpack_from('<I', out, 0)[0]:08X}")
            print(f"  hex    = {out.hex()}")
            return 0

    return 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _dispatch(args)
    except LenovoCtlError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
