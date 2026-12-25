r"""Immutable data models for EC, power, thermal, and WMI hardware telemetry."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class WriteResult(Generic[T]):
    before: T
    after: T
    verified: bool
    attempts: int
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "before": _serialize(self.before),
            "after": _serialize(self.after),
            "verified": self.verified,
            "attempts": self.attempts,
            "note": self.note,
        }


def _serialize(obj: Any) -> Any:
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if hasattr(obj, "__dataclass_fields__"):
        return asdict(obj)
    return obj


@dataclass(frozen=True)
class DustStatus:
    raw: str
    supported: bool
    running: bool


@dataclass(frozen=True)
class BatteryModeStatus:
    raw: str
    conservation_supported: bool
    conservation_enabled: bool
    rapid_supported: bool
    rapid_enabled: bool


@dataclass(frozen=True)
class AlsStatus:
    raw: str
    always_on_usb: bool
    usb_battery_mode: bool
    fnlock_supported: bool
    fnlock_enabled: bool
    prime_key: bool


@dataclass(frozen=True)
class BacklightStatus:
    supported: bool
    levels: int
    cap_raw: str
    cur_raw: str
    level: int | None
    auto_supported: bool
    auto_enabled: bool
    reserve_supported: bool
    reserve_enabled: bool
    reserve_raw: str


@dataclass(frozen=True)
class BatteryVersionInfo:
    raw_hex: str
    length: int
    cycle_count: int | None


@dataclass(frozen=True)
class BatteryGsbiInfo:
    raw_len: int
    raw_hex: str
    model: str | None = None
    manufacturer: str | None = None
    code: str | None = None
    chemistry: str | None = None
    design_capacity_mwh: int | None = None
    full_charge_capacity_mwh: int | None = None
    remaining_capacity_mwh: int | None = None
    health_pct: float | None = None
    wear_pct: float | None = None
    voltage_mv: int | None = None
    design_voltage_mv: int | None = None
    current_ma: int | None = None
    power_w: float | None = None
    temp_c: float | None = None


@dataclass(frozen=True)
class SystemPowerInfo:
    ac_online: bool
    ac_status: str
    charge_pct: int | None
    battery_flag: int
    charging: bool
    energy_saver: bool


@dataclass(frozen=True)
class ThermalModeStatus:
    registry_path: str
    its_current_setting: int | None = None
    its_current_setting_v: int | None = None
    its_fan_mode: int | None = None
    power_slider: int | None = None
    its_automatic_mode_setting: int | None = None
    error: str | None = None


@dataclass(frozen=True)
class FanSpec:
    num_of_fans: int
    fan_id: list[int]
    fan_min_speed: list[int]
    fan_max_speed: list[int]


@dataclass(frozen=True)
class PanelSpec:
    default_refresh_rate: int
    minimum_refresh_rate: int
    maximum_refresh_rate: int
    mode: int | None = None
    internal_panel_hw_id: int | None = None


@dataclass(frozen=True)
class BiosSetting:
    name: str
    value: str


@dataclass(frozen=True)
class FullStatus:
    dust_removal: DustStatus
    battery_mode: BatteryModeStatus
    als_usb_fnlock: AlsStatus
    keyboard_backlight: BacklightStatus
    thermal_mode: ThermalModeStatus
    system_power: SystemPowerInfo | None
    battery_version: BatteryVersionInfo
    battery_gsbi: BatteryGsbiInfo
    fans: FanSpec | None
    internal_panel: PanelSpec | None
    wmi_backend: str
    fans_error: str | None = None
    panel_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "dust_removal": asdict(self.dust_removal),
            "conservation": {
                "raw": self.battery_mode.raw,
                "supported": self.battery_mode.conservation_supported,
                "enabled": self.battery_mode.conservation_enabled,
            },
            "rapid_charge": {
                "raw": self.battery_mode.raw,
                "supported": self.battery_mode.rapid_supported,
                "enabled": self.battery_mode.rapid_enabled,
            },
            "als_usb_fnlock": asdict(self.als_usb_fnlock),
            "keyboard_backlight": asdict(self.keyboard_backlight),
            "thermal_mode": asdict(self.thermal_mode),
            "system_power": asdict(self.system_power) if self.system_power is not None else None,
            "battery_version": asdict(self.battery_version),
            "battery_gsbi": asdict(self.battery_gsbi),
            "fans": asdict(self.fans) if self.fans is not None else None,
            "internal_panel": asdict(self.internal_panel) if self.internal_panel is not None else None,
            "wmi_backend": self.wmi_backend,
            "fans_error": self.fans_error,
            "panel_error": self.panel_error,
        }
