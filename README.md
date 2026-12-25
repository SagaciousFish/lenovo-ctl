# lenovo-ctl

联想 ThinkBook / IdeaPad 分层式 EC 与硬件控制 CLI 工具（零常驻后台，基于 `\\.\EnergyDrv` / `AcpiVpc.sys`、`LenovoProcessManagement` SCM 与进程内 COM WMI）。

## 架构

```text
transport (energydrv / scm / power / wmi)
    ↓
features  (verify / fan / battery / input_hw / thermal / system_info)
    ↓
facade    (LenovoController)
    ↓
cli       (main / formatters)
```

- **进程内 COM WMI**：通过 `pywin32` 复用单个 `root/WMI` 连接，避免启动 PowerShell 子进程开销（缺失 `pywin32` 时自动回退到 PowerShell）。
- **写操作前后校验**：所有 `EnergyDrv` 写命令默认在写前检查支持位与当前状态，写后轮询读回校验（最多 10 次 × 60ms），可通过 `--no-verify` 跳过。
- **兼容性**：保留根目录 `lenovo_fan.py` 作为薄封装入口，原有 `status` / `start` / `stop` 用法继续可用。

## 安装与测试

```powershell
uv tool install --editable .
uv run --with pywin32 python -m unittest discover -s tests -v
```

## 常用命令

```powershell
lenovo-ctl status [--json]
lenovo-ctl dust {status,start,stop} [--no-verify]
lenovo-ctl conservation {status,on,off} [--no-verify]
lenovo-ctl rapid {status,on,off} [--no-verify]
lenovo-ctl usb {status,on,off} [--no-verify]
lenovo-ctl usb-battery {status,on,off} [--no-verify]
lenovo-ctl fnlock {status,on,off} [--no-verify]
lenovo-ctl backlight {status,0,1,2,3,off,low,high,auto} [--no-verify]
lenovo-ctl backlight-reserve {status,on,off} [--no-verify]
lenovo-ctl mode {status,quiet,auto,performance,geek}
lenovo-ctl battery
lenovo-ctl hardware
lenovo-ctl bios [--all]
lenovo-ctl raw <ioctl_hex> [in_hex] [--out-size N]
```
