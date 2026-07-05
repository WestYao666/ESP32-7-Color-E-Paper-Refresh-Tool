# ESP32-S3-Zero E-Paper Refresh Tool Test Plan

## 范围

- Windows CLI 自动化测试。
- ESP-IDF `esp32s3` 固件 build/flash/boot。
- ESP32-S3-Zero + Waveshare 7.3inch e-Paper HAT (F) 真实硬件刷新。
- 发现、状态、测试图案、清屏、图片发送、错误 token、busy 409、BUSY 故障路径。

## 硬件前置

按 [usage.md](usage.md) 接线：

| 墨水屏接口 | ESP32-S3-Zero |
| --- | --- |
| `VCC` | `3V3` |
| `GND` | `GND` |
| `DIN` | `GPIO4` |
| `CLK` | `GPIO5` |
| `CS` | `GPIO6` |
| `DC` | `GPIO9` |
| `RST` | `GPIO10` |
| `BUSY` | `GPIO1` |

确认未使用 `GPIO0`、`GPIO3`、`GPIO7/8`、`GPIO14/15/16/17/18`、`GPIO19/20`、`GPIO21`、`GPIO26~37`、`GPIO38/39/40/41/42`、`GPIO43/44`、`GPIO45/46`。

## 自动化测试

```powershell
py -3 -m pytest tests cli/tests -q
```

期望：全部通过。

## 固件构建与烧录

```powershell
cd firmware
. F:\esp-idf-v5.5.4\export.ps1
idf.py set-target esp32s3
idf.py build
idf.py -p COM3 flash
```

期望：

- `CONFIG_IDF_TARGET="esp32s3"`。
- `Project build complete`。
- 烧录目标识别为 ESP32-S3。
- app 分区空间充足。

## 网络与接口

```powershell
$env:PYTHONPATH="W:\project\ESP32C3_epaper\cli"
py -3 -m epaperctl.cli discover --json --timeout 10
py -3 -m epaperctl.cli status --host <ip> --timeout 5
```

期望：

- discover 返回 `type=epaper-server`、`display=waveshare-7in3f`、`width=800`、`height=480`、`colors=7`。
- status 返回 `idle` 或最近任务状态。

## 刷屏验收

```powershell
.\tools\diagnose_epaper_refresh.ps1 -Port COM3 -Host <ip> -DurationSeconds 240
```

期望：

- 串口出现 `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 clock=500000`。
- RST/DC self-test 读回随设置变化。
- `test-pattern` 进入 `queued -> refreshing -> done`。
- 脚本 `Acceptance summary` 显示刷新日志、BUSY 活动和最终 HTTP 状态符合预期。
- 肉眼确认屏幕有刷新、闪烁并显示 7 色测试图案。

## 错误路径

- 错误 token 写接口应返回 `auth_failed`，CLI exit code 非 0。
- 连续发起两个写任务，第二个应返回 `409 busy`。
- 断开 `BUSY` 或关闭屏幕供电后触发刷新，应进入 `epaper_init_failed` 或 `epaper_refresh_failed`，不能永久卡死。

## 记录要求

将每轮结果写入 [test_report.md](test_report.md)，至少包含：

- 串口号、IP、固件 target、烧录结果。
- discover/status 输出摘要。
- `SPI ready` 和 BUSY 相关关键日志。
- 肉眼观察到的屏幕刷新结果。
