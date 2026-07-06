# ESP32-S3-Zero 7.3 寸七色墨水屏刷新工具使用说明

本文记录 Waveshare ESP32-S3-Zero + Waveshare 7.3inch e-Paper HAT (F) 的硬件接线、固件构建、CLI 使用和排障步骤。

## 当前硬件接线

7.3inch e-Paper HAT (F) 使用 4-line SPI 写屏，不需要 `MISO`。当前推荐接线：

| 墨水屏接口 | 含义 | ESP32-S3-Zero GPIO |
| --- | --- | --- |
| `VCC` | 供电 | `3V3` |
| `GND` | 地 | `GND` |
| `DIN` | SPI MOSI | `GPIO4` |
| `CLK` | SPI SCK | `GPIO5` |
| `CS` | SPI CS | `GPIO6` |
| `DC` | 数据/命令选择 | `GPIO9` |
| `RST` | 复位 | `GPIO10` |
| `BUSY` | 忙信号输入 | `GPIO1` |

注意：

- 以 ESP32-S3-Zero 板卡丝印 GPIO 编号为准。
- HAT `VCC` 接 `3V3`，保持供电和控制引脚均为 3.3V 逻辑。
- 当前接线避开 `GPIO0` BOOT、`GPIO21` 板载 WS2812、`GPIO43/GPIO44` UART0。
- 继续避开 ESP32-S3 的高风险脚：`GPIO0/GPIO3/GPIO45/GPIO46` strapping、`GPIO19/GPIO20` USB/JTAG、`GPIO26~GPIO37` flash/PSRAM 相关脚。
- 按现场约束额外避开 `GPIO14/GPIO15/GPIO16/GPIO17/GPIO18/GPIO38/GPIO39/GPIO40/GPIO41/GPIO42/GPIO45`。
- 现场反馈 `GPIO7/GPIO8` 接屏会导致开发板无限重启，本轮也不作为推荐脚或候选脚。
- 当前固件串口应打印：`SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 host=SPI2 clock=500000`，随后 `control_bytewise=1`。
- `RST` 已恢复为 `GPIO10`。此前 `RST` 接入导致不稳定的判断来自墨水屏接反状态，当前作为历史排障记录保留。

参考资料：

- Waveshare ESP32-S3-Zero: https://docs.waveshare.net/ESP32-S3-Zero
- Waveshare 7.3inch e-Paper HAT (F): https://www.waveshare.net/wiki/7.3inch_e-Paper_HAT_(F)_Manual
- ESP-IDF ESP32-S3 GPIO: https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/gpio.html

## 固件配置

固件使用 ESP-IDF。Wi-Fi、token 和设备名保存在本地 `firmware/main/secrets.h`，仓库提供 `firmware/main/secrets.h.example`。

示例：

```c
#define EPAPER_WIFI_SSID "your-ssid"
#define EPAPER_WIFI_PASSWORD "your-password"
#define EPAPER_AUTH_TOKEN "change-me"
#define EPAPER_DEVICE_NAME "esp32s3-epaper"
```

## 固件构建与烧录

首版固件通过 board manifest 构建。当前已验证板卡为 `waveshare_esp32_s3_zero`，manifest 位于 `firmware/boards/waveshare_esp32_s3_zero_epaper_7in3f.json`。

```powershell
. F:\esp-idf-v5.5.4\export.ps1
.\tools\build_firmware.ps1 -Board waveshare_esp32_s3_zero
.\tools\build_firmware.ps1 -Board waveshare_esp32_s3_zero -Flash -Port COM3
```

如需看启动日志：

```powershell
cd firmware
idf.py -p COM3 monitor
```

期望看到：

```text
Board config board=waveshare_esp32_s3_zero chip=esp32s3 device=esp32s3-epaper display=waveshare_7in3f
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 host=SPI2 clock=500000
UDP discovery listening on 47373
HTTP server listening on 47374
esp32s3-epaper e-paper server started
```

新增开发板适配见 `docs/adding_firmware_board.md`。本地试验 manifest 放在 `firmware/boards/local/`，生成物放在 `firmware/generated/<board_id>/`，构建目录为 `firmware/build/<board_id>/`。

## CLI 使用

安装：

```powershell
cd cli
py -3.10 -m pip install -e .
```

也可以不安装，直接从仓库根目录使用：

```powershell
$env:PYTHONPATH="W:\project\ESP32C3_epaper\cli"
py -3 -m epaperctl.cli discover
```

常用命令：

```powershell
epaperctl discover
epaperctl status --host 192.168.31.243
epaperctl test-pattern --host 192.168.31.243 --token "<token>"
epaperctl clear --host 192.168.31.243 --color white --token "<token>"
epaperctl convert .\image.jpg
epaperctl send .\image.jpg --host 192.168.31.243 --token "<token>"
```

CLI token 优先级为 `--token`、环境变量 `EPAPER_AUTH_TOKEN`、`%USERPROFILE%\.epaperctl\config.json`。

## GUI 使用

GUI 使用 PySide6，源码运行前先安装 GUI 依赖：

```powershell
cd cli
py -3 -m pip install -e ".[gui]"
cd ..
py -3 tools\run_gui.py
```

也可以使用模块入口：

```powershell
$env:PYTHONPATH="W:\project\ESP32C3_epaper\cli"
py -3 -m epaperctl.gui
```

GUI 首版能力：

- 自动发现局域网内 e-paper Server；发现失败时可手动输入 IP。
- 打开普通图片并自动生成 7 色预览。
- 调整 `fit`、`dither`、旋转后自动刷新预览。
- 亮度、对比度、饱和度、gamma 使用 `0.50-1.50` 滑动条调整，并自动刷新预览。
- 打开 `800x480` BMP 时进入直发模式，不二次调参。
- 发送到屏幕、清屏、测试图案、读取状态。
- 打开包含 `selected.csv` 的候选集目录，选择任意候选图直接上屏。
- token 默认隐藏显示，保存位置沿用 `%USERPROFILE%\.epaperctl\config.json`。
- Windows 下 GUI 的设备发现辅助命令以无窗口方式执行，不应再出现短暂控制台弹窗。

Windows onefile 打包：

```powershell
.\tools\build_gui_onefile.ps1 -Clean
```

产物：

```text
dist\epaper-gui.exe
```

## 输出产物

CLI 每次转换默认生成：

```text
<stem>.epaper-800x480.<fit>.<dither>.bmp
<stem>.epaper-800x480.<fit>.<dither>.preview.png
```

`send` 默认保留转换产物。`convert --frame <path>` 会额外输出 `192000` 字节 packed frame，供协议或固件调试使用。

## 诊断脚本

辅助脚本会采集串口、触发测试图案、轮询 status，并筛出关键日志行。脚本优先使用环境变量 `EPAPER_AUTH_TOKEN`，否则从本地 `firmware/main/secrets.h` 读取 token 到变量；脚本不会打印 token。

```powershell
.\tools\diagnose_epaper_refresh.ps1 -Port COM3 -Host 192.168.31.243 -DurationSeconds 240
```

脚本默认值已指向当前 S3-Zero：`-Port COM3 -Host 192.168.31.243`。复测重点：

- `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 host=SPI2 clock=500000`
- `GPIO self-test name=RST pin=10 ...`
- `GPIO self-test name=DC pin=9 ...`
- `display refresh sequence start`
- `BUSY became active stage=display-refresh` 或明确的 `BUSY did not become active stage=display-refresh`

脚本末尾会输出 `Acceptance summary`，汇总是否看到 board manifest 对应的引脚日志、刷新开始/完成、BUSY 活动和最终 HTTP 状态。软件日志通过后仍需肉眼确认屏幕刷新并显示测试图案。多板卡诊断可传入 `-Board` 或 `-BoardFile`。

## 常见排障

- 发现不到设备：确认 PC 和 ESP32-S3-Zero 在同一局域网，检查 Windows 防火墙，必要时用 `--host` 指定 IP。
- `401 auth_failed`：确认 CLI token 与固件 `EPAPER_AUTH_TOKEN` 一致。
- `409 busy`：设备正在上传或刷新，等待当前任务完成后重试。
- `epaper_init_failed` / `epaper_refresh_failed`：检查屏幕供电、`DIN/CLK/CS/DC/RST/BUSY` 接线和串口日志。
- 4-line SPI 本身不是问题：本屏只需要 `MOSI/SCK/CS/DC/RST/BUSY`，不需要 `MISO`。
- 如果 `display-refresh` 阶段 BUSY 一直为高，固件会返回 `epaper_refresh_failed`，不再误报 `done`。优先检查 `BUSY=GPIO1`、HAT BUSY 引脚、HAT 供电、开关、FPC 排线和 `CS/CLK/MOSI/DC/RST` 是否有活动。
- 当前固件禁用 BUSY 内部 pull-up / pull-down，贴近 Waveshare sample 的普通输入行为。
