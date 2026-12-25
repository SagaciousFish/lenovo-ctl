r"""Chinese terminal formatters for lenovo_ctl data models."""

from __future__ import annotations

import json
from typing import Any

from ..models import (
    BacklightStatus,
    BatteryGsbiInfo,
    BatteryVersionInfo,
    BiosSetting,
    FanSpec,
    FullStatus,
    PanelSpec,
    SystemPowerInfo,
    ThermalModeStatus,
    WriteResult,
)


def yn(flag: bool) -> str:
    return "开启" if flag else "关闭"


def backlight_label(st: BacklightStatus) -> str:
    if not st.supported:
        return "不支持"
    if st.auto_enabled:
        return f"自动 (auto, raw={st.cur_raw})"
    names = {0: "关闭 (0)", 1: "低 (1)", 2: "高 (2)", 3: "自动/3 (3)"}
    return names.get(st.level if st.level is not None else -1, f"未知 ({st.level})")


def format_verify_suffix(result: WriteResult[Any]) -> str:
    if result.verified:
        return f"（已校验，重试 {result.attempts} 次）"
    return f"（{result.note or '未校验'}）"


def format_full_status(data: FullStatus) -> str:
    lines: list[str] = []
    d = data.dust_removal
    bm = data.battery_mode
    a = data.als_usb_fnlock
    k = data.keyboard_backlight
    t = data.thermal_mode
    sp = data.system_power
    bg = data.battery_gsbi
    bv = data.battery_version
    fans = data.fans
    panel = data.internal_panel

    lines.append(f"=== Lenovo EC / EnergyDrv 状态概览 (WMI={data.wmi_backend}) ===")
    lines.append(f"风扇清灰        : 支持={d.supported} | 正在清灰={d.running} (raw={d.raw})")
    if fans is not None:
        parts = []
        for idx, fid in enumerate(fans.fan_id):
            mn = fans.fan_min_speed[idx] if idx < len(fans.fan_min_speed) else "?"
            mx = fans.fan_max_speed[idx] if idx < len(fans.fan_max_speed) else "?"
            parts.append(f"Fan{fid}: {mn}~{mx} RPM")
        lines.append(f"风扇参数 (WMI)  : {fans.num_of_fans} 把风扇 ({', '.join(parts)})")
    elif data.fans_error:
        lines.append(f"风扇参数 (WMI)  : 读取失败 ({data.fans_error})")

    lines.append(
        f"电池养护模式    : {yn(bm.conservation_enabled)} (支持={bm.conservation_supported}, raw={bm.raw})"
    )
    lines.append(f"快速充电        : {yn(bm.rapid_enabled)} (支持={bm.rapid_supported})")
    lines.append(
        f"关机 USB 供电   : {yn(a.always_on_usb)} | 电池模式 USB 供电: {yn(a.usb_battery_mode)}"
    )
    lines.append(f"FnLock 锁定     : {yn(a.fnlock_enabled)} (支持={a.fnlock_supported}, raw={a.raw})")
    lines.append(
        f"键盘背光        : {backlight_label(k)} | 挡位数={k.levels} | 自动挡支持={k.auto_supported}"
    )
    lines.append(
        f"背光记忆/保留   : {yn(k.reserve_enabled)} (支持={k.reserve_supported}, raw={k.reserve_raw})"
    )
    if t.error is None:
        lines.append(
            "性能/散热模式   : "
            f"ITS_CurrentSetting={t.its_current_setting} | "
            f"ITS_FanMode={t.its_fan_mode} | "
            f"PowerSlider={t.power_slider}"
        )
    else:
        lines.append(f"性能/散热模式   : 读取失败 ({t.error})")

    if sp is not None:
        ac_str = "已插电" if sp.ac_online else "电池供电"
        chg_str = "正在充电" if sp.charging else "未充电"
        lines.append(f"系统供电        : {ac_str} | 电量={sp.charge_pct}% | {chg_str}")

    if bg.model is not None:
        lines.append(
            f"电池信息 (GSBI) : {bg.model} ({bg.manufacturer}, {bg.chemistry}) | "
            f"健康度={bg.health_pct}% ({bg.full_charge_capacity_mwh}/{bg.design_capacity_mwh} mWh) | "
            f"循环={bv.cycle_count} 次 | 温度={bg.temp_c}°C | "
            f"电压={bg.voltage_mv} mV | 功率={bg.power_w} W"
        )
    if panel is not None:
        lines.append(
            f"内屏刷新率(WMI) : 默认={panel.default_refresh_rate} Hz | "
            f"范围={panel.minimum_refresh_rate}~{panel.maximum_refresh_rate} Hz"
        )
    elif data.panel_error:
        lines.append(f"内屏刷新率(WMI) : 读取失败 ({data.panel_error})")
    return "\n".join(lines)


def format_battery_details(
    bg: BatteryGsbiInfo,
    bv: BatteryVersionInfo,
    bm_raw: str,
    conservation_on: bool,
    rapid_on: bool,
    sp: SystemPowerInfo | None,
) -> str:
    lines = ["=== 电池详细信息 (EnergyDrv GSBI + GetSystemPowerStatus) ==="]
    if bg.model is not None and bg.design_capacity_mwh is not None and bg.full_charge_capacity_mwh is not None and bg.remaining_capacity_mwh is not None:
        lines.append(f"型号 / 厂商     : {bg.model} / {bg.manufacturer} (代码: {bg.code})")
        lines.append(f"化学类型        : {bg.chemistry}")
        lines.append(f"设计容量        : {bg.design_capacity_mwh} mWh ({bg.design_capacity_mwh/1000:.2f} Wh)")
        lines.append(f"满充容量        : {bg.full_charge_capacity_mwh} mWh ({bg.full_charge_capacity_mwh/1000:.2f} Wh)")
        lines.append(f"当前剩余容量    : {bg.remaining_capacity_mwh} mWh ({bg.remaining_capacity_mwh/1000:.2f} Wh)")
        lines.append(f"健康度 / 损耗   : {bg.health_pct}% / {bg.wear_pct}%")
        lines.append(f"循环次数        : {bv.cycle_count}")
        lines.append(f"当前电压 / 设计 : {bg.voltage_mv} mV / {bg.design_voltage_mv} mV")
        lines.append(f"电流 / 功率     : {bg.current_ma} mA / {bg.power_w} W")
        lines.append(f"电池温度        : {bg.temp_c} °C")
    else:
        lines.append(f"GSBI 原始数据   : len={bg.raw_len} hex={bg.raw_hex}")
    lines.append(f"养护模式        : {yn(conservation_on)} (raw={bm_raw})")
    lines.append(f"快速充电        : {yn(rapid_on)}")
    if sp is not None:
        lines.append(
            f"系统状态        : AC={'在线' if sp.ac_online else '离线'} | "
            f"电量={sp.charge_pct}% | 充电中={sp.charging} | 省电模式={sp.energy_saver}"
        )
    return "\n".join(lines)


def format_hardware(
    devinfo: str,
    bv: BatteryVersionInfo,
    fans: FanSpec | None,
    panel: PanelSpec | None,
    wmi_backend: str,
) -> str:
    fans_dict = (
        {
            "NumOfFans": fans.num_of_fans,
            "FanId": fans.fan_id,
            "FanMinSpeed": fans.fan_min_speed,
            "FanMaxSpeed": fans.fan_max_speed,
        }
        if fans is not None
        else {}
    )
    panel_dict = (
        {
            "DefaultRefreshRate": panel.default_refresh_rate,
            "MinimumRefreshRate": panel.minimum_refresh_rate,
            "MaximumRefreshRate": panel.maximum_refresh_rate,
            "Mode": panel.mode,
            "InternalPanelHwID": panel.internal_panel_hw_id,
        }
        if panel is not None
        else {}
    )
    return "\n".join(
        [
            f"=== 硬件与固件信息 (EnergyDrv + WMI/{wmi_backend}) ===",
            f"DevInfo (0x831020DC) : {devinfo}",
            f"BatVer  (0x83102120) : len={bv.length} cycle={bv.cycle_count} hex={bv.raw_hex}",
            f"WMI 风扇数据         : {json.dumps(fans_dict, ensure_ascii=False)}",
            f"WMI 内屏刷新率       : {json.dumps(panel_dict, ensure_ascii=False)}",
        ]
    )


def format_thermal_status(t: ThermalModeStatus) -> str:
    lines = ["=== 性能/散热模式 (LenovoProcessManagement) ==="]
    if t.error is not None:
        lines.append(f"读取失败: {t.error}")
        return "\n".join(lines)
    pairs = [
        ("ITS_CurrentSetting", t.its_current_setting),
        ("ITS_CurrentSettingV", t.its_current_setting_v),
        ("ITS_FanMode", t.its_fan_mode),
        ("PowerSlider", t.power_slider),
        ("ITS_AutomaticModeSetting", t.its_automatic_mode_setting),
    ]
    for name, val in pairs:
        if val is not None:
            lines.append(f"  {name:<26} = {val}")
    lines.append("  可用控制命令: quiet(164/0xA4), auto(163/0xA3), performance(165/0xA5), geek(193/0xC1)")
    return "\n".join(lines)


def format_bios_settings(items: list[BiosSetting], backend: str) -> str:
    lines = [f"=== BIOS 设置 (共 {len(items)} 项, WMI={backend}) ==="]
    for it in items:
        lines.append(f"  {it.name:<32} = {it.value}")
    return "\n".join(lines)
