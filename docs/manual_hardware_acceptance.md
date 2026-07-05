# Manual Hardware Acceptance

## 前置条件

- ESP32-S3-Zero 已烧录当前 `esp32s3` 固件并连接 Wi-Fi。
- PC 与开发板在同一局域网。
- 屏幕按 [usage.md](usage.md) 接线：`VCC=3V3`、`GND=GND`、`DIN=GPIO4`、`CLK=GPIO5`、`CS=GPIO6`、`DC=GPIO9`、`RST=GPIO10`、`BUSY=GPIO1`。
- 不要把屏幕接到 `GPIO7/GPIO8`；现场反馈这两个脚接屏会导致开发板无限重启。
- HAT 开关、屏幕 FPC 排线和转接板锁扣均确认到位。

## 启动验收

```powershell
cd firmware
. F:\esp-idf-v5.5.4\export.ps1
idf.py -p COM3 monitor
```

期望日志：

```text
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 clock=500000
UDP discovery listening on 47373
HTTP server listening on 47374
ESP32-S3 e-paper server started
```

## 发现与状态

```powershell
$env:PYTHONPATH="W:\project\ESP32C3_epaper\cli"
py -3 -m epaperctl.cli discover --json --timeout 10
py -3 -m epaperctl.cli status --host <ip> --timeout 5
```

期望：发现设备且状态可查询。

## 测试图案

```powershell
.\tools\diagnose_epaper_refresh.ps1 -Port COM3 -Host <ip> -DurationSeconds 240
```

期望：

- HTTP 状态最终为 `done`。
- 串口出现 `display refresh sequence start` 和 `display refresh sequence done`。
- BUSY 在 `display-refresh` 阶段有低电平活动。
- 脚本 `Acceptance summary` 显示协议/日志路径通过。
- 肉眼确认屏幕刷新并显示测试图案。

## 清屏和图片发送

```powershell
py -3 -m epaperctl.cli clear --host <ip> --color white --token "<token>"
py -3 -m epaperctl.cli send .\sample.png --host <ip> --token "<token>" --fit contain --dither floyd
```

期望：屏幕分别清白、显示转换后的图片。

## BUSY 故障测试

1. 临时断开屏幕 `BUSY` 线，或关闭屏幕供电。
2. 执行 `test-pattern`。
3. 状态应进入 `error`，错误码为 `epaper_refresh_failed` 或 `epaper_init_failed`。
4. 恢复接线后再次执行 `clear` 或 `test-pattern`，应恢复为 `done`。

如不方便断线或断电，可记录为跳过，但最终硬件验收不能视为完整通过。
