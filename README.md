# ESP32 7-Color E-Paper Refresh Tool

这是一个用于 Waveshare 7.3inch e-Paper HAT (F) 的图片刷新工具。项目包含：

- Windows 端 CLI：图片转 7 色墨水屏格式、生成预览、发现局域网设备并上传刷新。
- Python GUI：提供图片预览、参数滑动调节、候选图选择、发送/清屏/测试图案等常用操作。
- ESP-IDF 固件：运行在 ESP 系列开发板上，提供 UDP 发现、HTTP 上传和异步刷屏服务。
- 多开发板适配：用 board manifest 描述芯片、引脚、SPI、控制信号、构建参数和验收要求。

当前已完成实机验收的组合是 **Waveshare ESP32-S3-Zero + Waveshare 7.3inch e-Paper HAT (F)**。

## 功能概览

- 将普通图片转换为 `800x480`、7 色电子墨水屏 BMP。
- 支持 `cover` / `contain` / `stretch` 适配模式。
- 支持 `none` / `floyd` / `ordered` / `atkinson` / `sierra` 抖动算法。
- 支持亮度、对比度、饱和度、gamma 调整。
- 默认生成 BMP 和对比预览图，便于上屏前检查效果。
- 支持 UDP 局域网自动发现，发现失败时可手动指定 IP。
- 支持 HTTP token 鉴权的写接口。
- 支持 GUI onefile 打包为 Windows 可执行文件。
- 支持通过 JSON manifest 新增 ESP32-C3、ESP32-S3 等开发板适配。

## 硬件

### 已验证硬件

| 项目 | 型号 |
| --- | --- |
| 开发板 | Waveshare ESP32-S3-Zero |
| 墨水屏 | Waveshare 7.3inch e-Paper HAT (F) |
| 分辨率 | `800x480` |
| 颜色 | 7 色 |
| Frame format | `epd7in3f-4bpp-packed-v1` |
| Frame bytes | `192000` |

实机验收记录见 [docs/manual_hardware_acceptance.md](docs/manual_hardware_acceptance.md)。

### Waveshare ESP32-S3-Zero 接线

7.3inch e-Paper HAT (F) 使用 4-line SPI，不需要 `MISO`。

| 墨水屏接口 | 含义 | ESP32-S3-Zero |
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

- `VCC` 使用 `3V3`，让供电和控制信号保持 3.3V 逻辑。
- `RST` 必须连接；本项目不维护无 RST 的固件配置。
- 以开发板丝印 GPIO 编号为准。
- 新增板卡时不要直接复用这组 GPIO，先按 [docs/adding_firmware_board.md](docs/adding_firmware_board.md) 检查 strapping、USB/JTAG、UART、flash/PSRAM 和板载外设占用。

## 仓库结构

```text
cli/                         Windows CLI 和 PySide6 GUI
firmware/                    ESP-IDF 固件
firmware/boards/             开发板 manifest
firmware/components/         墨水屏驱动和 board_config 组件
tools/                       构建、诊断、调参辅助脚本
docs/                        设计、协议、使用和硬件验收文档
sample/                      Waveshare/Arduino 驱动参考代码
tests/                       仓库级测试
```

## 快速开始

### 1. 准备固件配置

复制本地 secrets 文件，并填写 Wi-Fi、token 和设备名：

```powershell
Copy-Item firmware\main\secrets.h.example firmware\main\secrets.h
notepad firmware\main\secrets.h
```

示例字段：

```c
#define EPAPER_WIFI_SSID "your-ssid"
#define EPAPER_WIFI_PASSWORD "your-password"
#define EPAPER_AUTH_TOKEN "change-me"
#define EPAPER_DEVICE_NAME "esp32s3-epaper"
```

`firmware/main/secrets.h` 已被 `.gitignore` 忽略，不应提交到 GitHub。

### 2. 构建并烧录固件

项目使用 ESP-IDF。下面命令以已验证的 Waveshare ESP32-S3-Zero 为例：

```powershell
. F:\esp-idf-v5.5.4\export.ps1
.\tools\build_firmware.ps1 -Board waveshare_esp32_s3_zero -Flash -Port COM3
```

请按你的本机环境调整 ESP-IDF 路径和串口号。只构建不烧录：

```powershell
.\tools\build_firmware.ps1 -Board waveshare_esp32_s3_zero
```

查看串口日志：

```powershell
cd firmware
idf.py -p COM3 monitor
```

启动后应能看到类似日志：

```text
Board config board=waveshare_esp32_s3_zero chip=esp32s3 device=esp32s3-epaper
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 host=SPI2 clock=500000
UDP discovery listening on 47373
HTTP server listening on 47374
```

### 3. 安装 CLI

Python 版本要求为 `>=3.10`。

```powershell
cd cli
py -3 -m pip install -e .
cd ..
```

发现设备：

```powershell
epaperctl discover
```

发送测试图案：

```powershell
epaperctl test-pattern --host <device-ip> --token "<token>"
```

发送图片并等待刷新完成：

```powershell
epaperctl send .\image.jpg --host <device-ip> --token "<token>"
```

如果不传 `--host`，CLI 会尝试自动发现设备。token 读取优先级为：

1. 命令行参数 `--token`
2. 环境变量 `EPAPER_AUTH_TOKEN`
3. `%USERPROFILE%\.epaperctl\config.json`

### 4. 单独转换图片

```powershell
epaperctl convert .\image.jpg --fit cover --dither floyd
```

默认输出：

```text
<stem>.epaper-800x480.<fit>.<dither>.bmp
<stem>.epaper-800x480.<fit>.<dither>.preview.png
```

输出 packed frame：

```powershell
epaperctl convert .\image.jpg --frame .\image.frame
```

### 5. 运行 GUI

安装 GUI 依赖：

```powershell
cd cli
py -3 -m pip install -e ".[gui]"
cd ..
```

运行 GUI：

```powershell
epaperctl-gui
```

或从源码入口运行：

```powershell
py -3 tools\run_gui.py
```

GUI 支持：

- 自动发现或手动输入设备 IP。
- 打开图片并实时生成 7 色预览。
- 使用滑动条调整亮度、对比度、饱和度、gamma，范围为 `0.50-1.50`。
- 选择 fit、dither 和旋转策略。
- 发送图片、清屏、测试图案、读取状态。
- 打开调参候选集目录，并选择任意候选图直接上屏。

打包为 Windows onefile：

```powershell
.\tools\build_gui_onefile.ps1 -Clean
```

输出文件位于：

```text
dist\epaper-gui.exe
```

`dist/` 是本地构建产物，默认不提交。

## 图片调参与候选集

生成多组候选 BMP 和预览图：

```powershell
py -3 tools\generate_epaper_tuning_matrix.py .\image.jpg --profile wide --limit 24
```

也可以自定义参数列表：

```powershell
py -3 tools\generate_epaper_tuning_matrix.py .\image.jpg `
  --brightness-list 0.8,1.0,1.2 `
  --contrast-list 0.9,1.0,1.1 `
  --saturation-list 0.8,1.0,1.2 `
  --gamma-list 0.8,1.0,1.2
```

生成目录中的 `selected.csv` 可被 GUI 读取，用于挑选候选图上屏。

## 多开发板适配

开发板适配由 `firmware/boards/*.json` 描述。当前仓库包含：

| Board ID | 说明 |
| --- | --- |
| `waveshare_esp32_s3_zero` | 已实机验收的 Waveshare ESP32-S3-Zero |
| `generic_esp32s3_epaper_7in3f` | ESP32-S3 通用模板 |
| `generic_esp32c3_epaper_7in3f` | ESP32-C3 通用模板 |

校验 manifest：

```powershell
.\tools\build_firmware.ps1 -Board waveshare_esp32_s3_zero -ValidateOnly
```

使用本地 manifest 构建：

```powershell
.\tools\build_firmware.ps1 -BoardFile firmware\boards\local\my_board_epaper_7in3f.json
```

新增开发板前请阅读 [docs/adding_firmware_board.md](docs/adding_firmware_board.md)。设计细节见 [docs/firmware_board_adapter_design.md](docs/firmware_board_adapter_design.md)。

## 诊断

诊断脚本会监听串口、触发测试图案、轮询 HTTP 状态，并汇总关键日志：

```powershell
.\tools\diagnose_epaper_refresh.ps1 -Port COM3 -Host <device-ip> -Board waveshare_esp32_s3_zero -DurationSeconds 240
```

常见问题：

- 发现不到设备：确认 PC 和开发板在同一局域网；必要时用 `--host` 指定 IP。
- `401 auth_failed`：CLI token 与固件 `EPAPER_AUTH_TOKEN` 不一致。
- `409 busy`：设备正在上传或刷新，等待当前任务结束后重试。
- 屏幕不刷新：检查 `VCC=3V3`、FPC 排线方向、`DIN/CLK/CS/DC/RST/BUSY` 接线和串口日志。
- 4-line SPI 不是问题：本屏不需要 `MISO`。

更完整的使用和排障说明见 [docs/usage.md](docs/usage.md)。

## 协议

固件提供：

- UDP discovery：端口 `47373`
- HTTP API：端口 `47374`
- 写接口 token header：`X-Epaper-Token`
- 上传格式：`epd7in3f-4bpp-packed-v1`

协议细节见 [docs/protocol.md](docs/protocol.md)。

## 测试

运行 Python 测试：

```powershell
py -3 -m pytest tests cli/tests -q
```

当前实机验收记录显示，`waveshare_esp32_s3_zero` 已完成构建、烧录、发现、测试图案刷新和 BUSY 活动观察。软件测试和硬件验收是两类检查：修改图像转换、协议或 board manifest 后，建议同时运行自动化测试并做一次实机刷新。

## 开发注意事项

- 不要提交 `firmware/main/secrets.h`。
- 不要提交 `firmware/build/`、`firmware/generated/`、`out/`、`build/`、`dist/`。
- 新 board 先放在 `firmware/boards/local/`，通过硬件验收后再提升到 `firmware/boards/`。
- 只读接口和 UDP 发现不鉴权；token 只用于防止局域网内误操作，不是强安全边界。

## License

当前仓库还没有包含 `LICENSE` 文件。公开到 GitHub 并接受第三方使用或贡献前，建议先补充明确的开源许可证。
