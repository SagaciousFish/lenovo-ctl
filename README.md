<div align="center">

# lenovo-ctl

**零常驻后台的联想 ThinkBook / IdeaPad EC 与硬件控制 CLI**

*Lightweight, layered Python CLI talking directly to `\\.\EnergyDrv` (`AcpiVpc.sys`), SCM, and in-process COM WMI — no bloatware, no extra kernel filter drivers.*

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows&logoColor=white)
![Daemon](https://img.shields.io/badge/Background%20Daemon-None-2EA043)
![Driver](https://img.shields.io/badge/Driver-AcpiVpc.sys%20%2F%20EnergyDrv-555555)
![License](https://img.shields.io/badge/License-MIT-blue)

</div>

---

## 为什么做 `lenovo-ctl`？

- **告别臃肿管家与额外过滤驱动**：像强力风扇清灰、电池养护、快充、FnLock、关机 USB 供电、键盘背光等功能，实际执行者都是主板 **EC 固件** 与系统保留的原厂硬件驱动 **`AcpiVpc.sys`（`\\.\EnergyDrv`）**，根本不需要常驻一整套电脑管家或第三方安全过滤驱动。
- **真正零后台、快启动**：用完即走，不驻留托盘、不挂钩子；通过 `pywin32` 复用进程内 `root/WMI` COM 连接，省掉每次启动 PowerShell 子进程的开销（缺失 `pywin32` 时仍可自动回退到 PowerShell）。
- **默认写前后状态校验**：写入前先核验硬件支持位（不支持时直接拦下，不发无效 IOCTL），写入后轮询读回确认（默认最多 10 次 × 60ms），避免“命令看似成功、硬件其实没变”。
- **对脚本与极客友好**：支持 `--json` 结构化输出、`raw` 原始 IOCTL 调试命令，以及清晰的 Python 门面 API（`LenovoController`）。

---

## 快速预览

```text
> lenovo-ctl status
=== Lenovo EC / EnergyDrv 状态概览 (WMI=com) ===
风扇清灰        : 支持=True | 正在清灰=False (raw=0x00000085)
风扇参数 (WMI)  : 2 把风扇 (Fan1: 1700~4300 RPM, Fan2: 1200~4600 RPM)
电池养护模式    : 关闭 (支持=True, raw=0x00A60205)
快速充电        : 开启 (支持=True)
关机 USB 供电   : 开启 | 电池模式 USB 供电: 关闭
FnLock 锁定     : 开启 (支持=True, raw=0x00004EC0)
键盘背光        : 自动 (auto, raw=0x00010007) | 挡位数=3 | 自动挡支持=True
背光记忆/保留   : 关闭 (支持=True, raw=0x00000001)
性能/散热模式   : ITS_CurrentSetting=3 | ITS_FanMode=4 | PowerSlider=4
系统供电        : 已插电 | 电量=85% | 正在充电
电池信息 (GSBI) : L24Nxxxx (OEM, LiP) | 健康度=91.5% (77740/85000 mWh) | 循环=120 次 | 温度=38.5°C | 电压=17700 mV | 功率=21.50 W
内屏刷新率(WMI) : 默认=60 Hz | 范围=60~165 Hz

> lenovo-ctl dust start
强力风扇清灰: 开启 (0x00000085 -> 0x00000087) （已校验，重试 1 次）

> lenovo-ctl conservation on
电池养护模式: 关闭 -> 开启 （已校验，重试 1 次）
```

> 以上示例中的电池型号、容量与温度均为示意占位值。

---

## 功能一览

| 命令 | 说明 | 底层通道 | 写后校验 |
| --- | --- | --- | --- |
| `status [--json]` | 一键查看全部 EC / 电池 / 散热 / WMI 状态（默认命令） | 汇总全部只读接口 | — |
| `dust {status,start,stop}` | 强力风扇清灰（兼容 `start` / `stop` 快捷命令） | `EnergyDrv` `0x831020C4` / `0x831020C0` | 支持（`--no-verify`） |
| `conservation {status,on,off}` | 电池养护模式（充电上限保护） | `EnergyDrv` `0x831020F8` | 支持（`--no-verify`） |
| `rapid {status,on,off}` | 快速充电开关 | `EnergyDrv` `0x831020F8` | 支持（`--no-verify`） |
| `usb {status,on,off}` | 关机 USB 供电（Always-On USB） | `EnergyDrv` `0x831020E8` | 支持（`--no-verify`） |
| `usb-battery {status,on,off}` | 电池模式下允许关机 USB 供电 | `EnergyDrv` `0x831020E8` | 支持（`--no-verify`） |
| `fnlock {status,on,off}` | Fn 键锁定开关 | `EnergyDrv` `0x831020E8` | 支持（`--no-verify`） |
| `backlight {status,0,1,2,3,off,low,high,auto}` | 键盘背光（自动适配 1 / 2 / 3 挡含自动挡机型） | `EnergyDrv` `0x83102144` | 支持（`--no-verify`） |
| `backlight-reserve {status,on,off}` | 键盘背光记忆 / 保留 | `EnergyDrv` `0x83102154` | 支持（`--no-verify`） |
| `mode {status,quiet,auto,performance,geek}` | 性能 / 散热模式切换 | `LenovoProcessManagement` SCM | 延迟读回前后值 |
| `battery` | 电池 GSBI 详情、健康度、循环次数、温度与充放电功率 | `0x83102138` + `0x83102120` + Win32 | — |
| `hardware` | 风扇数量/RPM 范围、内屏刷新率、`DevInfo`、`BatVer` | `0x831020DC` / `0x83102120` + WMI | — |
| `bios [--all]` | 读取 `Lenovo_BiosSetting`（默认筛选电源/USB/键盘项） | `root/WMI`（只读） | — |
| `raw <ioctl_hex> [in_hex] [--out-size N]` | 向 `\\.\EnergyDrv` 发送原始 IOCTL（调试用） | `DeviceIoControl` | — |

---

## 安装与快速开始

### 1. 全局安装（推荐，`uv`）

```powershell
# 直接从 GitHub 安装全局命令 lenovo-ctl
uv tool install git+https://github.com/SagaciousFish/lenovo-ctl.git

# 或在克隆后的仓库目录中以可编辑模式安装
git clone https://github.com/SagaciousFish/lenovo-ctl.git
cd lenovo-ctl
uv tool install --editable .
```

### 2. 使用 `pip` 或兼容脚本

```powershell
pip install .
# 或者直接运行根目录薄封装入口（无需安装，缺失 pywin32 时自动回退 PowerShell）
python lenovo_fan.py status
```

### 3. 常用命令

```powershell
lenovo-ctl status                     # 状态总览
lenovo-ctl status --json              # JSON 输出，方便接脚本或监控
lenovo-ctl dust start                 # 开启强力风扇清灰
lenovo-ctl dust stop                  # 停止强力风扇清灰
lenovo-ctl conservation on            # 开启电池养护模式
lenovo-ctl mode performance           # 切换到高性能/野兽模式
lenovo-ctl bios --all                 # 列出全部 Lenovo_BiosSetting
lenovo-ctl raw 0x831020C4 0e000000 --out-size 4
```

> 写入类命令（及部分系统上打开 `\\.\EnergyDrv`）建议在**管理员终端**中运行。

---

## 软件架构

采用清晰的三层解耦 + 门面模式，所有底层传输均可替换为 mock 对象，方便离线测试：

```mermaid
flowchart TD
    CLI["CLI Layer (cli/main.py, cli/formatters.py)"] --> Facade["Facade (LenovoController)"]
    Facade --> Features["Features Layer (verify, fan, battery, input_hw, thermal, system_info)"]
    Features --> EDrv["EnergyDrvTransport (DeviceIoControl)"]
    Features --> SCM["ScmTransport (advapi32 + winreg)"]
    Features --> Pwr["Power (GetSystemPowerStatus)"]
    Features --> WMI["WmiTransport (COM pywin32 / PowerShell fallback)"]
    EDrv --> HW["Windows Kernel & EC (AcpiVpc.sys / ACPI\\VPC2004)"]
    SCM --> Svc["LenovoProcessManagement Service"]
    WMI --> Bios["root/WMI (FAN_TEST_DATA, PANEL, Lenovo_BiosSetting)"]
```

- **`transport/`**：仅负责 Win32 API、SCM、注册表与 COM WMI 连接管理（无业务逻辑）。
- **`features/`**：封装领域协议解析、能力位检查、不可变 `dataclass` 模型与 `verified_write` 校验逻辑。
- **`facade.py`**：通过 `LenovoController` 上下文管理器统一复用设备句柄与 WMI 连接。
- **`cli/`**：`argparse` 入口与终端/JSON 格式化，与核心库完全分离。

---

## 作为 Python 库调用

```python
from lenovo_ctl import LenovoController

with LenovoController() as ctl:
    status = ctl.full_status()
    print(status.fans, status.battery_gsbi.health_pct)

    # 写前检查支持位，写后轮询校验
    res = ctl.battery.set_conservation(True)
    print(res.before.conservation_enabled, "->", res.after.conservation_enabled, res.attempts)
```

---

## 底层协议速查

### `\\.\EnergyDrv`（`AcpiVpc.sys`）IOCTL

| IOCTL | 用途 | 输入 | 输出 / 位定义 |
| --- | --- | --- | --- |
| `0x831020C4` | 查询清灰支持与状态 | `<I(0x0E)` (4B) | `bit 0` 支持，`bit 1` 运行中 |
| `0x831020C0` | 控制风扇清灰 | `<3I(6, 1, 1\|0)` (12B) | 无 |
| `0x831020DC` | 设备信息 `DevInfo` | `<I(0)` (4B) | 4B 状态字 |
| `0x831020E8` | USB / FnLock 状态与控制 | 查 `0x02`；USB `0x0A/0x0B`；电池USB `0x13/0x12`；FnLock `0x0F/0x0E` | `0x80` USB，`0x8000` 电池USB，`0x200` FnLock支持，`0x400` FnLock开关 |
| `0x831020F8` | 电池养护 / 快充 | 查 `0xFF`；养护 `0x03/0x05`；快充 `0x07/0x08` | `bit 17/19` 支持，`0x20` 养护开，`0x04` 快充开 |
| `0x83102120` | 电池版本与循环次数 | `<I(0)` (4B) | `+0x00` `u16` 循环次数 |
| `0x83102138` | 电池 GSBI 遥测 | `<I(1)` (4B) | 设计/满充/剩余容量（×10 mWh）、电压、电流、温度（K×10）、型号/厂商 |
| `0x83102144` | 键盘背光 | 能力 `0x01`；查 `(L<<4)\|0x02`；设 `(V<<16)\|(L<<4)\|0x03` | `bit 0` 支持，`cap>>1` 挡位数；3 挡下 `bit 16` 自动挡能力、`level==3` 自动挡 |
| `0x83102154` | 键盘背光记忆/保留 | 能力 `0x01`；查 `0x02`；设 `(V<<16)\|0x13` | `bit 0` 支持，`>>1` 状态 |

### `LenovoProcessManagement` SCM 控制码

| 模式 | 控制码 | 说明 |
| --- | --- | --- |
| `quiet` | `164` (`0xA4`) | 安静 / 省电模式（BSM） |
| `auto` | `163` (`0xA3`) | 智能 / 均衡模式（Intelligent） |
| `performance` | `165` (`0xA5`) | 高性能 / 野兽模式（EPM） |
| `geek` | `193` (`0xC1`) | 极客自定义模式（GeekCustomize） |

---

## 兼容性与安全提示

- **适用机型**：搭载 `ACPI\VPC2004` / `AcpiVpc.sys`（`\\.\EnergyDrv`）驱动的 Lenovo **ThinkBook / IdeaPad / Yoga / Slim** 系列；不同机型/BIOS 支持的开关位可能存在差异，本工具会在写操作前检查支持位。
- **不适用说明**：ThinkPad 系列通常走 `IBMPmDrv` 接口，Legion 拯救者系列建议使用专门的 Legion 工具集。
- **安全提示**：`raw` 子命令直接向内核驱动发送自定义 IOCTL，仅用于调试只读探测，请勿随意写入未知控制码。
- **免责声明**：本工具为非官方开源项目，涉及底层 EC/硬件控制接口，请自行评估风险后使用。

---

## 开发与测试

```powershell
# 运行离线单元测试（基于 FakeEnergyDrv / FakeScm / FakeWmi，不操作真实硬件）
uv run --with pywin32 python -m unittest discover -s tests -v
```

---

## License

MIT License — 详见 [LICENSE](LICENSE)。
