# ESP32-S3-Zero E-Paper Refresh Tool Test Report

日期：2026-07-05

## 当前状态

当前开发板已切换为 Waveshare ESP32-S3-Zero。旧 ESP32-C3 排查记录保留为历史记录，不再作为当前接线依据。

当前推荐接线：`VCC=3V3`、`GND=GND`、`DIN=GPIO4`、`CLK=GPIO5`、`CS=GPIO6`、`DC=GPIO9`、`RST=GPIO10`、`BUSY=GPIO1`。该方案避开用户新增要求中的 `GPIO14/GPIO15/GPIO16/GPIO17/GPIO18/GPIO38/GPIO39/GPIO40/GPIO41/GPIO42/GPIO45`；现场反馈 `GPIO7/GPIO8` 接屏会导致开发板无限重启，因此 `GPIO7/GPIO8` 也不是当前推荐脚或候选脚。`2026-07-05` 用户确认墨水屏接反是根因，前面 `RST` 接入导致不稳定和无刷新的判断作为历史排障记录保留；当前固件已恢复硬复位和 deep sleep，`RST` 恢复为 `GPIO10`。

本轮 S3-Zero 适配结果：

| 命令/检查 | 结果 |
| --- | --- |
| `[System.IO.Ports.SerialPort]::GetPortNames()` | 当前可用串口包含 `COM3`、`COM7`、`COM8`；`COM3` 是 USB Serial/JTAG 设备 |
| `. F:\esp-idf-v5.5.4\export.ps1; python -m esptool --port COM3 chip_id` | 通过：识别 `ESP32-S3-PICO-1`，MAC `70:04:1d:dc:1d:cc` |
| `idf.py set-target esp32s3; idf.py build` | 通过：生成 `esp32s3_epaper.bin`，app `0xd1930` bytes，factory partition `0x180000` bytes，剩余 `0xae6d0` bytes |
| `idf.py -p COM3 flash` | 通过：bootloader/app/partition table 写入并 hash verified |
| `py -3 -m epaperctl.cli discover --json --timeout 10` | 通过：发现 `192.168.31.243`，返回 `type=epaper-server`、`width=800`、`height=480`、`colors=7`、`http=47374`、`busy=false` |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 5` | 通过：返回 `state=idle` |
| 设备标识更新后 `idf.py build` | 通过：生成 `esp32s3_epaper.bin`，app `0xcedb0` bytes，factory partition `0x180000` bytes，剩余 `0xb1250` bytes |
| 设备标识更新后 `idf.py -p COM3 flash` | 通过：识别 `ESP32-S3-PICO-1`，bootloader/app/partition table 写入并 hash verified |
| 定向 UDP 探针发 `EPAPER_DISCOVER_V1` 到 `192.168.31.243:47373` | 通过：返回 `device_id=esp32s3-epaper-dc1dcc`、`device_name=esp32s3-epaper`、`device=esp32s3-epaper` |
| 最终 `py -3 -m epaperctl.cli discover --json --timeout 10` | 通过：发现 `192.168.31.243`，返回 `device_id=esp32s3-epaper-dc1dcc`、`device_name=esp32s3-epaper`、`device=esp32s3-epaper` |
| 最终 `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 5` | 通过：返回 `state=idle` |

本轮还将 ESP32-S3-Zero console 配置切到 USB Serial/JTAG，避免依赖 UART0 `GPIO43/GPIO44`，并保持该组引脚不用于墨水屏接线。

当前尚未执行 S3-Zero 新接线后的刷屏硬件验收。必须先按新接线把屏幕线束从 C3 方案改到 S3-Zero 方案，再运行：

```powershell
.\tools\diagnose_epaper_refresh.ps1 -Port COM3 -Host 192.168.31.243 -DurationSeconds 240
```

期望串口关键行：

```text
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 clock=500000
```

## ESP32-C3 历史记录

以下记录是 ESP32-C3 阶段的历史排查，结论用于说明为什么迁移到 S3-Zero，不再作为当前接线或命令依据。

注意：本节中出现的 `CS=GPIO7/IO07` 等配置均为 ESP32-C3 阶段的历史诊断接线，不适用于当前 ESP32-S3-Zero 方案。当前现场结论已将 `GPIO7/GPIO8` 作为接屏失败脚处理，不再推荐继续接屏测试。

第三轮硬件验收、discovery 修复复测和屏幕未刷新问题复核已执行。本轮未读取或输出 `firmware/main/secrets.h`。

软件自动化、固件 build、COM4 烧录、串口启动、Wi-Fi 入网、CLI discovery、默认单设备选择、HTTP status、`test-pattern`、`clear --color white`、`send`、错误 token、busy 409 均已完成到可观测的协议成功状态。

当前硬件问题：用户反馈屏幕未刷新。`RST` 已改接到 `GPIO10/IO10`，input-output/GPIO self-test 版固件复测显示 `RST` 读回已正常，旧复位线诊断问题解除。当前问题转为：`BUSY` 在 `power-on` / `display-refresh` 阶段未进入低电平等待，屏幕控制器没有表现出真实刷新忙状态。4-line SPI 本身符合 Waveshare 7.3inch e-Paper HAT (F) 的写屏要求，不是根因。本轮按用户建议低风险换 BUSY IO：`GPIO4/IO04` 是旧 CLK 线，当前 SPI 已迁到 `GPIO2/IO02` 后空闲，且不是 USB、UART 或 BOOT 保留脚，因此改作 BUSY 输入；其余接线不变。

## 已执行命令

| 命令 | 结果 |
| --- | --- |
| `py -3 -m pytest tests cli/tests -q` | 通过：`17 passed in 13.66s` |
| `firmware/main/secrets.h` 字段检查 | 通过：SSID、password、token、device name 四个宏均存在且非空 |
| `[System.IO.Ports.SerialPort]::GetPortNames()` | 通过：发现 `COM4`、`COM7`、`COM8` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build` | 通过：`Project build complete`；app `0xde510` bytes，factory partition `0x180000` bytes，剩余 `0xa1af0` bytes |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM4 flash` | 通过：识别 ESP32-C3，MAC `60:55:f9:79:73:e4`，bootloader/app/partition table 写入并 hash verified |
| 有超时串口采集脚本，COM4，115200，70s | 通过：采集 106 行，获取设备 IP `192.168.31.19` |
| `py -3 -m epaperctl.cli discover --json --timeout 3` | 通过：发现 `192.168.31.19`，返回 `type=epaper-server`、`width=800`、`height=480`、`colors=7`、`http=47374`、`busy=false` |
| `py -3 -m epaperctl.cli status --timeout 3` | 通过：不带 `--host`，通过默认 discovery 自动选择单设备，返回最近任务 `done` |
| UDP 探针发 `EPAPER_DISCOVER_V1` 到 `192.168.31.19:47373` | 通过：收到设备 JSON |
| UDP 探针发 `EPAPER_DISCOVER_V1` 到 `255.255.255.255:47373` | 第三轮修复前失败：timeout；修复后 CLI 已通过 directed broadcast 自动发现 |
| UDP 探针发 `EPAPER_DISCOVER_V1` 到 `192.168.31.255:47373` | 通过：收到设备 JSON |
| `py -3 -m epaperctl.cli status --host 192.168.31.19` | 通过：`state=idle`，无错误 |
| `py -3 -m epaperctl.cli test-pattern --host 192.168.31.19 --token <redacted>` | 通过：返回 `202 queued`，后续 status 为 `done` |
| `py -3 -m epaperctl.cli clear --host 192.168.31.19 --color white --token <redacted>` | 通过：返回 `202 queued`，后续 status 为 `done` |
| `py -3 -m epaperctl.cli send <temp>\hw_send_test.png --host 192.168.31.19 --token <redacted> --fit stretch --dither none --rotate 0 --output-dir <temp>\out --wait-timeout 260` | 通过：生成 BMP/preview，返回 `202 queued`，轮询 `refreshing -> done` |
| `py -3 -m epaperctl.cli clear --host 192.168.31.19 --color white --token definitely-wrong-token` | 通过错误路径：返回 `auth_failed`，CLI exit code `1`；后续 status 仍为上一任务 `done` |
| 连续两次 `POST /api/v1/test-pattern` | 通过错误路径：第一笔 `202 queued`，第二笔 `409 busy`，第一笔最终 `done` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，屏幕未刷新诊断补丁后 | 通过：`Project build complete`；app `0xdee70` bytes，factory partition `0x180000` bytes，剩余 `0xa1190` bytes |
| 诊断固件 `test-pattern` 串口日志复核 | 发现明确硬件/引脚问题：旧 `RST=GPIO0` 下 `reset high` 后仍读回 `RST=0`；BUSY 在 after-reset/power-on/display-refresh 均为 `initial=1 final=1 waited_ms=0` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，RST 改为 `GPIO10/IO10` 后 | 通过：`Project build complete`；app `0xdee70` bytes，factory partition `0x180000` bytes，剩余 `0xa1190` bytes |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM4 flash`，RST 改为 `GPIO10/IO10` 后 | 通过：识别 ESP32-C3，bootloader/app/partition table 写入并 hash verified；等待现场将屏幕 `RST` 线改接到 `GPIO10/IO10` 后复测 |
| `GPIO10/IO10` 改线后 `test-pattern` 复测 | 仍显示 `reset high/after reset RST=0`，且 BUSY wait 仍全部 `initial=1 final=1 waited_ms=0`。复核后认为旧诊断方式存在 output-only GPIO 读回盲点，需要用 input-output 模式和 GPIO self-test 再判定真实电平 |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，加入 GPIO self-test 后 | 通过：`Project build complete`；app `0xdf290` bytes，factory partition `0x180000` bytes，剩余 `0xa0d70` bytes |
| `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240`，`RST=GPIO10/IO10` + input-output/GPIO self-test 固件 | API 通过：CLI 返回 `queued/done`，无 token 输出；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260704-233221.log` |
| input-output 版固件 `test-pattern` 复测 | RST 已正常：`reset high/after reset RST=1`、`reset low RST=0`；但 BUSY 在 after-reset/power-on/display-refresh/power-off 阶段全部 `initial=1 final=1 waited_ms=0`，屏幕仍无真实刷新忙状态 |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，加入 BUSY 活动检测后 | 通过：`Project build complete`；app `0xdf470` bytes，factory partition `0x180000` bytes，剩余 `0xa0b90` bytes |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM4 flash`，加入 BUSY 活动检测后 | 通过：识别 ESP32-C3，bootloader/app/partition table 写入并 hash verified |
| `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240`，BUSY 活动检测固件 | 通过错误路径：CLI 返回 `queued -> refreshing -> error`，错误码 `epaper_refresh_failed`；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260704-234132.log` |
| 用户重插屏幕排线后再次运行 `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240` | 仍为错误路径：CLI 返回 `queued -> refreshing -> error`，错误码 `epaper_refresh_failed`；RST 正常，BUSY 在 `display-refresh` 后仍未进入低电平；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260704-235622.log` |
| BUSY GPIO 配置调整 | 将 `GPIO5` BUSY 从内部上拉输入改为普通输入，禁用 internal pull-up / pull-down，贴近 Waveshare Arduino sample 的 `pinMode(BUSY_PIN, INPUT)` |
| `py -3 -m pytest tests cli/tests -q`，BUSY 普通输入调整后 | 通过：`17 passed in 13.22s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，BUSY 普通输入调整后 | 通过：`Project build complete`；app `0xdf470` bytes，factory partition `0x180000` bytes，剩余 `0xa0b90` bytes |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM4 flash`，BUSY 普通输入调整后 | 通过：识别 ESP32-C3，bootloader/app/partition table 写入并 hash verified |
| `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240`，BUSY 普通输入固件 | 仍为错误路径：CLI 返回 `queued -> refreshing -> error`，错误码 `epaper_refresh_failed`；BUSY 禁用内部上拉/下拉后仍为高，`display-refresh` 未进入忙状态；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-000316.log` |
| 用户将 HAT `VCC` 从 `5V` 改接到 `3V3` 后再次运行 `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240` | 仍为错误路径：CLI 返回 `queued -> refreshing -> error`，错误码 `epaper_refresh_failed`；RST 正常，BUSY 在 `display-refresh` 后仍未进入低电平；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-001006.log` |
| 原生 SPI2 引脚诊断固件调整 | ESP32-C3 历史诊断：为排除 GPIO matrix 或非原生 SPI 引脚变量，当时将 `DIN/MOSI` 从 `GPIO6` 改为 `GPIO3/IO03`，将 `CLK/SCK` 从 `GPIO4` 改为 `GPIO2/IO02`；`GPIO2/IO02` 是 LuatOS ESP32-C3-CORE 板卡原生 `SPI2_CK`，`CS=GPIO7/IO07`、`DC=GPIO1`、`RST=GPIO10/IO10`、`BUSY=GPIO5` 不变。当时要求改线后重新烧录并复测；该项不是当前 S3-Zero 推荐方案 |
| `py -3 -m pytest tests cli/tests -q`，原生 SPI2 引脚调整后 | 通过：`17 passed in 14.33s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，原生 SPI2 引脚调整后 | 通过：`Project build complete`；app `0xdf470` bytes，factory partition `0x180000` bytes，剩余 `0xa0b90` bytes |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM4 flash`，原生 SPI2 引脚调整后 | 通过：识别 ESP32-C3，bootloader/app/partition table 写入并 hash verified |
| 用户改接 `DIN=GPIO3/IO03`、`CLK=GPIO2/IO02` 后运行 `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240` | 仍为错误路径：CLI 返回 `queued -> refreshing -> error`，错误码 `epaper_refresh_failed`；RST 正常，BUSY 在 `display-refresh` 后仍未进入低电平；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-004736.log` |
| SPI 时序诊断固件调整 | 将 SPI clock 从 `2MHz` 降到 `500kHz`；保留原生 SPI2 引脚、BUSY 活动检测、BUSY 普通输入、RST/DC self-test。新增 `SPI_CONTROL_BYTEWISE_DEBUG=1`，命令、初始化参数和刷新/电源控制单字节数据按 byte-wise transaction 发送，使硬件 CS 更接近 Waveshare sample 的每字节 `CS low -> transfer -> CS high`；像素帧数据仍批量发送 |
| `py -3 -m pytest tests cli/tests -q`，SPI 时序诊断调整后 | 通过：`17 passed in 14.25s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，SPI 时序诊断调整后 | 通过：`Project build complete`；app `0xdf5b0` bytes，factory partition `0x180000` bytes，剩余 `0xa0a50` bytes |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM4 flash`，SPI 时序诊断调整后 | 通过：识别 ESP32-C3，bootloader/app/partition table 写入并 hash verified |
| `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240`，`500kHz` + byte-wise 控制诊断固件 | 仍为错误路径：CLI 返回 `queued -> refreshing -> error`，错误码 `epaper_refresh_failed`；RST 正常，BUSY 在 `display-refresh` 后仍未进入低电平；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-005531.log` |
| BUSY 换 IO 诊断固件调整 | 选择 `GPIO4/IO04` 作为新 BUSY。理由：这是旧 CLK 线，当前 SPI 已迁到 `GPIO2/IO02` 后空闲；同时避开 USB `GPIO18/19`、UART `GPIO20/21`、BOOT/绑带 `GPIO8/9` 和旧问题 `GPIO0`。固件只将 `PIN_BUSY` 从 `GPIO5` 改为 `GPIO4`，仍保持普通输入、禁用内部 pull-up / pull-down |
| `py -3 -m pytest tests cli/tests -q`，BUSY 换 IO 调整后 | 通过：`17 passed in 14.72s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build`，BUSY 换 IO 调整后 | 通过：`Project build complete`；app `0xdf5b0` bytes，factory partition `0x180000` bytes，剩余 `0xa0a50` bytes |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM4 flash`，BUSY 换 IO 调整后 | 通过：识别 ESP32-C3，bootloader/app/partition table 写入并 hash verified |
| 用户将 `BUSY` 从 `GPIO5` 改接到 `GPIO4/IO04` 后运行 `.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240` | 仍为错误路径：CLI 返回 `queued -> refreshing -> error`，错误码 `epaper_refresh_failed`；BUSY 在 `display-refresh` 后仍未进入低电平；串口日志保存到 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-012917.log` |

## 屏幕未刷新复核

用户反馈：HTTP/API 状态显示任务完成，但真实屏幕没有刷新。

复核结论：

- 4-line SPI 不是当前预期问题。`docs/usage.md` 已记录：Waveshare 7.3inch e-Paper HAT (F) 是 4-line SPI 写屏方式，当前固件只使用 `MOSI/SCK/CS/DC/RST/BUSY`，不需要 `MISO`。
- `RST=GPIO10/IO10` 复测通过，旧复位线诊断问题解除。关键日志显示：
  - `before reset pin levels: BUSY=1 DC=1 RST=1`
  - `reset high pin levels: BUSY=1 DC=1 RST=1`
  - `reset low pin levels: BUSY=1 DC=1 RST=0`
  - `after reset pin levels: BUSY=1 DC=1 RST=1`
- 当前异常集中在 BUSY：`BUSY wait start/done stage=after-reset level/initial/final=1 waited_ms=0`、`power-on initial=1 final=1 waited_ms=0`、`display-refresh initial=1 final=1 waited_ms=0`。也就是说固件发出了 `display refresh sequence` 并记录 `test pattern done`，但屏幕控制器没有表现出真实刷新忙状态。
- 当前固件已增加刷新阶段 BUSY 活动检测：发送 `0x12` 后必须观察到 `BUSY` 进入低电平再回高；如果 `display-refresh` 阶段 BUSY 始终为高，固件会返回错误并记录 `BUSY did not become active stage=display-refresh`，不再将任务标记为 `done`。
- BUSY 活动检测固件复测通过错误路径：HTTP status 从 `refreshing` 进入 `error`，`error_code=epaper_refresh_failed`，串口记录 `BUSY did not become active stage=display-refresh initial=1 waited_ms=3000`、`test pattern failed: ESP_ERR_INVALID_STATE`。
- 新诊断日志路径：`C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260704-233221.log`。
- BUSY 活动检测日志路径：`C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260704-234132.log`。
- 重插屏幕排线后复测日志路径：`C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260704-235622.log`。结果仍是 `epaper_refresh_failed`，说明单纯重插排线没有让屏幕控制器在刷新阶段产生 BUSY 活动。
- 当前低风险诊断调整：禁用 BUSY 的 ESP32-C3 内部 pull-up / pull-down，改为普通输入，贴近 Waveshare sample。这样 BUSY 断线或浮空更容易暴露为异常，而不是被内部上拉保持为高电平。
- BUSY 普通输入固件复测后仍失败：`BUSY did not become active stage=display-refresh initial=1 waited_ms=3000`，日志路径 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-000316.log`。这说明 BUSY 恒高不是 ESP32-C3 内部上拉造成的，下一步更偏向检查 HAT/屏幕侧 BUSY 输出、屏幕供电/开关/排线，或 SPI/控制线是否实际到达 HAT。
- 用户反馈当前 HAT `VCC` 接到了 `5V`。按“VCC 与其他控制引脚电平一致”的排障原则，ESP32-C3 的 `DIN/CLK/CS/DC/RST` 均为 3.3V 逻辑，因此下一轮应先把 HAT `VCC` 改接到 `3V3` 后复测，排除 5V 供电/电平转换差异对 BUSY 和 SPI 识别的影响。
- 用户已将 HAT `VCC` 改接到 `3V3`，复测仍失败：`BUSY did not become active stage=display-refresh initial=1 waited_ms=3000`，日志路径 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-001006.log`。供电电平一致后故障不变，当前更偏向 SPI/控制线没有被屏幕控制器识别，或 HAT/屏幕侧仍未进入工作状态。
- 当时的低风险排除项是把 SPI 改到 LuatOS ESP32-C3-CORE 文档中的原生 SPI2 引脚：`DIN=GPIO3/IO03`、`CLK=GPIO2/IO02`、`CS=GPIO7/IO07`。其中 `GPIO2/IO02` 是板卡原生 `SPI2_CK`，用作屏幕 `CLK/SCK`。该记录仅为 ESP32-C3 历史诊断，不是当前 S3-Zero 推荐方案。
- 原生 SPI2 引脚复测后故障不变：`BUSY did not become active stage=display-refresh initial=1 waited_ms=3000`，日志路径 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-004736.log`。这基本排除了 GPIO matrix / 非原生 SPI 引脚作为主要原因。
- 本轮进一步降低 SPI 时钟到 `500kHz`，并开启控制字节 byte-wise 诊断。当前 `spi_device_transmit()` 使用 ESP-IDF 硬件 CS：每个 transaction 期间 CS 拉低、结束后释放；原实现中 `send_command()` 和 `send_data_byte()` 本身已是一字节 transaction，但初始化参数数组会在一个 transaction 内连续发送多个 byte。Waveshare sample 的 `SpiTransfer()` 是每 byte 手动 `CS low -> SPI.transfer(byte) -> CS high`，因此本轮只让命令、初始化参数和刷新/电源控制小数据按 byte-wise 发送；帧数据仍批量发送，降低诊断风险。
- `500kHz` + byte-wise 控制诊断复测后故障仍不变：`BUSY did not become active stage=display-refresh initial=1 waited_ms=3000`，日志路径 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-005531.log`。这进一步降低了 SPI 时钟和 CS 事务粒度导致问题的可能性。
- 本轮低风险换 BUSY IO：`GPIO4/IO04` 原为旧 `CLK` 接线，当前 SPI `CLK` 已迁到 `GPIO2/IO02`，因此 `GPIO4/IO04` 空闲；该脚不是 USB、UART 或 BOOT 保留脚，适合作为普通输入。固件只把 `PIN_BUSY` 从 `GPIO5` 改到 `GPIO4`，保持普通输入且无内部 pull-up / pull-down。
- BUSY 换到 `GPIO4/IO04` 后复测仍失败：`BUSY did not become active stage=display-refresh initial=1 waited_ms=3000`，日志路径 `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-012917.log`。这基本排除了 ESP32-C3 `GPIO5` 本身或该接线孔位作为主要原因。
- 当时排查重点转为屏幕侧连接与供电：屏幕供电、HAT 开关、排线、`BUSY=GPIO4/IO04` 接线，以及 `DIN=GPIO3`、`CLK=GPIO2`、`CS=GPIO7`、`DC=GPIO1`。该记录仅为 ESP32-C3 历史诊断，不是当前 S3-Zero 推荐方案。

ESP32-C3 当时复测项：

1. 等待用户目视确认屏幕是否有任何变化，包括闪烁、局部变色、残影或完全无变化。
2. 复查屏幕供电与 HAT 开关，确认屏幕/HAT 确实处于上电可刷新状态。
3. 复查排线方向和插紧状态；如 HAT 有屏幕接口锁扣，确认锁扣压紧。
4. 将屏幕/HAT `BUSY` 改接到 `GPIO4/IO04`，确认接到屏幕/HAT 的 `BUSY` 而不是相邻脚。
5. 复查 SPI 与控制线：`DIN=GPIO3/IO03`、`CLK=GPIO2/IO02`、`CS=GPIO7/IO07`、`DC=GPIO1`、`RST=GPIO10/IO10`、`BUSY=GPIO4/IO04`。该项仅为 ESP32-C3 历史复测记录，当前 S3-Zero 不使用 `GPIO7/GPIO8` 接屏。
6. 必要时用万用表测量 HAT 供电、电平，或用逻辑分析仪观察 `CLK/MOSI/CS/DC/RST/BUSY`。重点确认执行 `test-pattern` 时 `CS/CLK/MOSI/DC` 有活动，`RST` 有高低翻转，`BUSY` 是否来自屏幕控制器。
7. 可继续使用复测辅助脚本自动采集串口日志、触发 `test-pattern`、轮询 status，并输出关键诊断行。脚本不会打印 token；它会优先使用 `EPAPER_AUTH_TOKEN`，否则从本地 `firmware/main/secrets.h` 读取 token 到变量。

```powershell
.\tools\diagnose_epaper_refresh.ps1 -Port COM4 -Host 192.168.31.19 -DurationSeconds 240
```

脚本内部参数名为 `DeviceHost`，但保留了 `-Host` 别名，以上命令仍可用。若只验证脚本参数绑定和计划打印、不读取 token、不打开串口、不触发刷屏，可追加 `-NoTrigger`。

8. 如需手动复测，也可以打开串口 monitor 后执行：

```powershell
epaperctl test-pattern --host 192.168.31.19 --token <token>
```

9. 记录脚本输出的日志路径，以及串口中的 `SPI ready`、`pin levels`、`BUSY wait start/done`、`display refresh sequence start/done`、`test pattern start/done`。
10. 如果 BUSY 在 `display-refresh` 阶段仍一直为 `1`，新固件应返回 `epaper_refresh_failed`，串口应出现 `BUSY did not become active stage=display-refresh`。当前 BUSY 已禁用内部上拉/下拉；若仍恒高，优先按硬件侧继续排查；这表示固件没有看到屏幕进入忙状态。

## 串口日志摘要

已确认以下关键日志出现：

- `device_id=esp32c3-epaper-7973e4`
- `SPIFFS mounted total=956561 used=0`
- 旧固件日志：`SPI ready MOSI=6 SCK=4 CS=7 DC=1 RST=0 BUSY=5 clock=2000000`
- RST 改线后固件日志：`SPI ready MOSI=6 SCK=4 CS=7 DC=1 RST=10 BUSY=5 clock=2000000`
- 原生 SPI2 引脚诊断固件历史预期日志：`SPI ready MOSI=3 SCK=2 CS=7 DC=1 RST=10 BUSY=5 clock=2000000`
- SPI 时序诊断固件历史预期日志：`SPI ready MOSI=3 SCK=2 CS=7 DC=1 RST=10 BUSY=5 clock=500000`，随后应出现 `control_bytewise=1`
- BUSY 换 IO 诊断固件预期日志：`SPI ready MOSI=3 SCK=2 CS=7 DC=1 RST=10 BUSY=4 clock=500000`，随后应出现 `control_bytewise=1`
- `RST=GPIO10/IO10` 复测：`reset high/after reset RST=1`，`reset low RST=0`
- 当前 BUSY 异常：`after-reset`、`power-on`、`display-refresh` 均为 `initial/final=1 waited_ms=0`
- `Wi-Fi station started ssid=<redacted>`
- `UDP discovery listening on 47373`
- `HTTP server listening on 47374`
- `ESP32-C3 e-paper server started`
- `Wi-Fi connected ip=192.168.31.19`

串口日志显示服务启动后才入网；HTTP status 可直连访问，说明服务和 Wi-Fi 后续可用。

## 功能验收结果

### Build / Flash / Boot

通过。固件使用真实 `secrets.h` 构建，COM4 烧录成功，串口启动日志完整，Wi-Fi 获取 IP `192.168.31.19`。

### Discover

通过。修复后的 `epaperctl discover --json --timeout 3` 已发现设备：

```json
[
  {
    "type": "epaper-server",
    "version": 1,
    "device_id": "esp32c3-epaper-7973e4",
    "device_name": "esp32c3-epaper",
    "device": "esp32c3-epaper",
    "display": "waveshare-7in3f",
    "width": 800,
    "height": 480,
    "colors": 7,
    "http": 47374,
    "busy": false,
    "host": "192.168.31.19"
  }
]
```

默认单设备选择路径也通过：`epaperctl status --timeout 3` 不带 `--host` 可自动发现并查询状态。

### Status

通过。直连 `status --host 192.168.31.19` 返回 `idle`；discovery 默认路径 `status --timeout 3` 返回最近任务 `done`，无错误。

### Test Pattern

协议/API 通过。命令返回 `{"job_id": "120640-001", "state": "queued"}`，后续 status 返回 `done`、`progress=100`、无错误。

屏幕显示状态：未目视确认。测试 agent 没有摄像头或用户确认输入，不能断言真实屏幕已显示 7 色测试图案。

### Clear White

协议/API 通过。命令返回 `{"job_id": "138399-002", "state": "queued"}`，后续 status 返回 `done`、`progress=100`、无错误。

屏幕显示状态：未目视确认，不能断言屏幕实际清为白色。

### Send Test Image

协议/API 通过。CLI 生成：

- `hw_send_test.epaper-800x480.stretch.none.bmp`
- `hw_send_test.epaper-800x480.stretch.none.preview.png`

上传后返回 `{"job_id": "165181-003", "state": "queued"}`，轮询状态为 `refreshing -> done`。

屏幕显示状态：未目视确认，不能断言屏幕实际显示测试图片。

### Wrong Token

通过。错误 token 调用写接口返回：

```json
{
  "state": "error",
  "job_id": "165181-003",
  "error_code": "auth_failed",
  "error_message": "token missing or invalid"
}
```

CLI exit code 为 `1`。后续 status 仍为上一任务 `done`，说明错误 token 没有覆盖当前任务状态。

### Busy 409

通过。连续两次 `POST /api/v1/test-pattern`：

- 第一笔：`202 {"job_id":"205163-004","state":"queued"}`
- 第二笔：`409 {"state":"error","job_id":"205163-004","error_code":"busy","error_message":"device is busy"}`
- 第一笔最终 status：`done`

## ESP32-C3 历史发现的问题

### High

无。

### Medium

1. 屏幕未刷新已由用户反馈确认，是当前硬件验收问题。API/status 成功不能再视为屏幕显示通过。
2. `RST=GPIO10/IO10` 复测已正常，旧复位线问题解除；当前 BUSY 在 `display-refresh` 阶段未进入低电平等待，屏幕控制器没有表现出真实刷新忙状态。新固件已将此类 BUSY 无活动判定为刷新失败，避免误报 `done`。
3. 当时记录的下一步是烧录 BUSY 换 IO 固件并按新接线复测：`DIN=GPIO3/IO03`、`CLK=GPIO2/IO02`、`CS=GPIO7/IO07`、`DC=GPIO1`、`RST=GPIO10/IO10`、`BUSY=GPIO4/IO04`、`VCC=3V3`。该项仅为 ESP32-C3 历史复测计划，不是当前 S3-Zero 推荐方案。
4. BUSY 断线/屏幕断电超时未执行。该测试需要物理断开 BUSY 或屏幕供电，当前未做硬件破坏性/干预操作。

### Low

1. 默认 `python` 仍可能指向 ESP-IDF Python；CLI 测试建议继续使用 `py -3` 或项目虚拟环境。

## ESP32-C3 历史阻塞项

- 剩余人工验收步骤见 [manual_hardware_acceptance.md](manual_hardware_acceptance.md)。
- 用户已反馈屏幕未刷新；`RST=GPIO10/IO10` 读回已正常，BUSY 活动检测固件已确认 `display-refresh` 无 BUSY 活动时进入 `error` / `epaper_refresh_failed`。ESP32-C3 历史阶段已禁用 BUSY 内部上拉/下拉、将 SPI 改到原生 SPI2 引脚，并将 SPI 降到 `500kHz` 且启用控制字节 byte-wise 诊断；当时还把 BUSY 从 `GPIO5` 改到 `GPIO4/IO04` 并计划按新 BUSY 接线复测。该项不是当前 S3-Zero 推荐方案。
- 需要人工操作硬件执行 BUSY 断线/屏幕断电超时测试；如不方便断线或断电，可按清单记录为跳过。

## ESP32-C3 历史最终验收结论

软件 + 协议 + 网络验收已完成。

已达到：构建、烧录、启动、Wi-Fi、CLI discovery、默认单设备选择、HTTP status、写接口任务流、错误 token、busy 409。

未达到人工硬件最终验收：当前存在屏幕未刷新硬件问题，且 BUSY 超时硬件故障路径未验证。

剩余两项的执行命令、预期结果和可跳过条件已补充到 [manual_hardware_acceptance.md](manual_hardware_acceptance.md)。

## 2026-07-05 测试工程师复核记录

本次复核未读取或输出 `firmware/main/secrets.h` 的密码/token。

| 检查项 | 结果 |
| --- | --- |
| `py -3 -m pytest tests cli/tests -q` | 通过：`17 passed in 13.41s` |
| `firmware` target | 通过：`firmware/sdkconfig` 为 `CONFIG_IDF_TARGET="esp32s3"`；`firmware/build/project_description.json` 为 `"target": "esp32s3"` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build` | 通过：`Project build complete`；`esp32s3_epaper.bin` size `0xcedb0`，factory partition `0x180000`，剩余 `0xb1250` |
| `py -3 -m epaperctl.cli discover --json --timeout 5` | 通过：发现 `device_name=esp32s3-epaper`、`device_id=esp32s3-epaper-dc1dcc`、`host=192.168.31.243`、`http=47374`、`busy=false` |
| `py -3 -m epaperctl.cli status --timeout 5` | 通过：自动发现单设备并返回 `state=idle`、无错误 |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 5` | 通过：返回 `state=idle`、无错误 |
| 当前接线文档 | 历史记录：当时记录 S3-Zero 推荐接线 `VCC=3V3`、`GND=GND`、`DIN=GPIO4`、`CLK=GPIO5`、`CS=GPIO6`、`DC=GPIO15`、`RST=GPIO16`、`BUSY=GPIO1`；后续已按新增避让要求调整为 `DC=GPIO9`、`RST=GPIO10`，又因 `RST` 线接入后重启改为当前 `RST=GPIO11` |
| 固件接线定义 | 历史记录：当时固件定义 `PIN_MOSI=GPIO_NUM_4`、`PIN_SCK=GPIO_NUM_5`、`PIN_CS=GPIO_NUM_6`、`PIN_DC=GPIO_NUM_15`、`PIN_RST=GPIO_NUM_16`、`PIN_BUSY=GPIO_NUM_1`；中间曾按新增避让要求调整到 `PIN_DC=GPIO_NUM_7`、`PIN_RST=GPIO_NUM_8`，现场反馈 `GPIO7/GPIO8` 接屏会无限重启后改为 `PIN_DC=GPIO_NUM_9`、`PIN_RST=GPIO_NUM_10`，随后因拔下屏幕 `RST` 线后开发板不再重启，当前已改为 `PIN_RST=GPIO_NUM_11` |
| S3-Zero 真实硬件刷新测试 | 未完成：当前记录仍明确写着 S3-Zero 新接线后的刷屏硬件验收尚未执行；本次复核只验证到设备发现和只读 status 可用 |

下一步真实硬件刷新验收命令：

```powershell
.\tools\diagnose_epaper_refresh.ps1 -Port COM3 -Host 192.168.31.243 -DurationSeconds 240
```

验收通过条件：HTTP 状态最终为 `done`，串口出现 `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=11 BUSY=1 clock=500000`、`display refresh sequence start/done`，`BUSY` 在 `display-refresh` 阶段有活动，脚本 `Acceptance summary` 显示协议/日志路径通过，且肉眼确认屏幕刷新并显示测试图案。

## 2026-07-05 诊断脚本增强复核

为降低 S3-Zero 现场验收误操作风险，已将 `tools/diagnose_epaper_refresh.ps1` 默认目标从 C3 历史值更新为当前 S3-Zero：`-Port COM3 -Host 192.168.31.243`。脚本末尾新增 `Acceptance summary`，汇总 S3-Zero 引脚日志、刷新开始/完成、BUSY 活动、BUSY 无活动失败和最终 HTTP 状态。

| 检查项 | 结果 |
| --- | --- |
| `.\tools\diagnose_epaper_refresh.ps1 -NoTrigger` | 通过：默认 `Serial port: COM3`、`Device host: 192.168.31.243`，并说明会汇总 S3-Zero hardware acceptance signals |
| `py -3 -m pytest tests cli/tests -q` | 通过：`17 passed in 13.54s` |
| `py -3 -m epaperctl.cli discover --json --timeout 3` | 通过：发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243` |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 5` | 通过：返回 `state=idle` |

真实屏幕刷新验收仍未执行，原因不变：需要先按 S3-Zero 当前接线实际连接屏幕，并由用户肉眼确认屏幕刷新结果。

## 2026-07-05 新增 IO 避让约束调整

用户要求避免使用 `GPIO14/GPIO15/GPIO16/GPIO17/GPIO18/GPIO38/GPIO39/GPIO40/GPIO41/GPIO42/GPIO45`。上一版 S3-Zero 接线中 `DC=GPIO15`、`RST=GPIO16` 命中该约束，已更换。

现场进一步反馈：`GPIO7/GPIO8` 连上屏幕后开发板无限重启，因此 `GPIO7/GPIO8` 也从当前候选中移除。当时改用 `DC=GPIO9`、`RST=GPIO10`。

复核结论：`GPIO7/GPIO8` 本轮按现场失败脚处理，不再推荐继续接屏测试。`2026-07-05 14:23` 复测网络发现和状态接口通过：`py -3 -m epaperctl.cli discover --json --timeout 10` 发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243`，`py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 5` 返回 `state=idle`，说明避开 `GPIO7/GPIO8` 后当前服务运行态稳定。

随后用户反馈：拔下屏幕 `RST` 线后开发板不再重启。该现象将问题进一步聚焦到屏幕 `RST` 线、接点或 `GPIO10` 这一路。为排除原 `RST=GPIO10` 线路变量，当前固件和文档已改为 `PIN_RST=GPIO_NUM_11`，诊断脚本也按 `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=11 BUSY=1 clock=500000` 验收。下一轮必须确认屏幕 HAT 的 `RST` 线接到 ESP32-S3-Zero 的 `GPIO11` 普通 GPIO，不要接到板载 `RESET/RST/EN` 复位端。

当前有效接线：

| 墨水屏接口 | ESP32-S3-Zero |
| --- | --- |
| `VCC` | `3V3` |
| `GND` | `GND` |
| `DIN` | `GPIO4` |
| `CLK` | `GPIO5` |
| `CS` | `GPIO6` |
| `DC` | `GPIO9` |
| `RST` | `GPIO11` |
| `BUSY` | `GPIO1` |

当前预期串口日志：

```text
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=11 BUSY=1 clock=500000
```

## 2026-07-05 RST 线导致重启后的 GPIO11 调整

用户反馈：拔下屏幕 `RST` 线后开发板不再重启。该现象说明当前重启问题集中在屏幕 `RST` 线、接点或原 `RST=GPIO10` 线路。为降低现场风险，已将屏幕 `RST` 改到 `GPIO11`，并明确要求不要把屏幕 HAT 的 `RST` 接到 ESP32-S3-Zero 的板载 `RESET/RST/EN` 复位端。

当前有效接线更新为：`VCC=3V3`、`GND=GND`、`DIN=GPIO4`、`CLK=GPIO5`、`CS=GPIO6`、`DC=GPIO9`、`RST=GPIO11`、`BUSY=GPIO1`。

| 检查项 | 结果 |
| --- | --- |
| 固件引脚定义 | 通过：`PIN_MOSI=GPIO_NUM_4`、`PIN_SCK=GPIO_NUM_5`、`PIN_CS=GPIO_NUM_6`、`PIN_DC=GPIO_NUM_9`、`PIN_RST=GPIO_NUM_11`、`PIN_BUSY=GPIO_NUM_1` |
| `py -3 -m pytest tests cli/tests -q` | 通过：`17 passed in 13.50s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build` | 通过：`Project build complete`；`esp32s3_epaper.bin` size `0xcedb0`，factory partition `0x180000`，剩余 `0xb1250` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM3 flash` | 通过：识别 `ESP32-S3-PICO-1`，MAC `70:04:1d:dc:1d:cc`，bootloader/app/partition table 写入并 hash verified |
| `.\tools\diagnose_epaper_refresh.ps1 -NoTrigger` | 通过：默认 `COM3`、`192.168.31.243`、`240s`、`115200`，不触发刷屏 |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 8` | 通过：返回 `state=idle` |
| `py -3 -m epaperctl.cli discover --json --timeout 8` | 通过：发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243` |

下一步现场动作：保持屏幕 `RST` 暂时不要接回 `GPIO10`；把屏幕 HAT `RST` 接到 ESP32-S3-Zero `GPIO11`，确认接的是普通 GPIO11 而不是板载复位端。若一接 `GPIO11` 仍重启，优先检查这根 RST 杜邦线、HAT RST 针脚、相邻针脚短接、HAT 供电和排线方向。

## 2026-07-05 Discovery 稳定性增强

现场复核时出现过 `status --host 192.168.31.243` 正常但 UDP/broadcast `discover` 偶发返回空列表的情况。为满足 Windows CLI 自动寻找局域网 Server 的要求，保留原 UDP discovery，同时新增只读 HTTP fallback：

- 固件新增 `GET /api/v1/info`，返回 `type=device_id=device_name=device/display/width/height/colors/http/busy` 等与 UDP discovery 一致的身份信息。
- CLI 在 UDP discovery 没有结果时，读取本机 ARP 表中的局域网候选 IP，短超时访问 `/api/v1/info`，只接受 `type=epaper-server` 的响应。
- 该 fallback 不读取 token、不触发刷新、不改变上传/刷新协议。

| 检查项 | 结果 |
| --- | --- |
| `py -3 -m pytest tests cli/tests -q` | 通过：`18 passed in 14.07s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build` | 通过：`Project build complete`；`esp32s3_epaper.bin` size `0xcee40`，factory partition `0x180000`，剩余 `0xb11c0` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM3 flash` | 通过：识别 `ESP32-S3-PICO-1`，MAC `70:04:1d:dc:1d:cc`，写入并 hash verified |
| `Invoke-RestMethod http://192.168.31.243:47374/api/v1/info` | 通过：返回 `type=epaper-server`、`device_id=esp32s3-epaper-dc1dcc`、`device_name=esp32s3-epaper`、`display=waveshare-7in3f`、`busy=false` |
| `py -3 -m epaperctl.cli discover --json --timeout 12` | 通过：发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243` |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 8` | 通过：返回 `state=idle` |

## 2026-07-05 RST=GPIO11 接屏后真实验收失败

用户确认已把屏幕 `RST` 接到 `GPIO11`。随后执行真实刷屏验收：

```powershell
.\tools\diagnose_epaper_refresh.ps1 -DurationSeconds 240
```

结果：未进入有效刷屏流程。诊断脚本启动时串口采集失败，`test-pattern` 返回超时，最终没有看到 `display refresh sequence`、BUSY 活动或 HTTP `done/error` 结论。日志路径：

```text
C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-145719.log
```

进一步只读复核显示：

| 检查项 | 结果 |
| --- | --- |
| `GPIO self-test name=RST pin=11` | 通过：`set=1 readback=1`、`set=0 readback=0`、`set=1 readback=1` |
| `SPI ready` | 通过：`SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=11 BUSY=1 clock=500000` |
| 启动阶段 pin levels | `after bus init pin levels: BUSY=1 DC=1 RST=1` |
| Wi-Fi 阶段 | 多次看到 `wifi:connected with WEST`，但未稳定看到 `Wi-Fi connected ip=192.168.31.243` |
| 网络复核 | 等待 60 秒后 `discover` 返回 `[]`，`status --host 192.168.31.243` 返回空对象/不可用，`ping 192.168.31.243` 为本机网卡报告 destination host unreachable，ARP 表中无 `70-04-1d-dc-1d-cc` |

自动重连串口采集显示设备反复出现：

```text
rst:0x15 (USB_UART_CHIP_RESET)
GPIO self-test name=RST pin=11 ...
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=11 BUSY=1 clock=500000
wifi:connected with WEST ...
```

当前判断：`RST=GPIO11` 接线本身可以被 GPIO 正常驱动和读回，但屏幕 `RST` 释放后设备无法稳定运行到可用 IP/HTTP 状态。问题已从“GPIO10 是否可用”收敛为“屏幕 RST 线接入后导致整机不稳定”。下一步必须先做硬件隔离验证：

1. 拔下屏幕 `RST` 线，保持其他线不变，确认设备是否恢复 `discover/status`。
2. 如果拔下 `RST` 后恢复，优先检查屏幕 `RST` 杜邦线、HAT `RST` 针脚、相邻脚短接、HAT 供电能力，以及 RST 释放屏幕后是否引入电流/电平问题。
3. 在确认设备能稳定联网前，不再触发 `test-pattern`，避免把复位问题误判为刷屏失败。

补充只读复核：后续未触发刷屏，仅运行 discovery/status，设备重新恢复在线：

| 检查项 | 结果 |
| --- | --- |
| `py -3 -m epaperctl.cli discover --json --timeout 12` | 通过：发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243` |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 8` | 通过：返回 `state=idle` |

该结果只能证明设备当前网络服务恢复，不能单独证明屏幕 `RST` 接线已经稳定；下一步仍需现场确认 `RST` 线当前状态。

用户随后确认已拔下屏幕 `RST` 线，其他线保持不变。只读隔离验证结果：

| 检查项 | 结果 |
| --- | --- |
| `py -3 -m epaperctl.cli discover --json --timeout 12` | 通过：发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243`，`busy=false` |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 8` | 通过：返回 `state=idle` |
| `GET /api/v1/info` | 通过：返回 `type=epaper-server`、`device_id=esp32s3-epaper-dc1dcc`、`display=waveshare-7in3f`、`busy=false` |
| `ping 192.168.31.243` | 通过：3/3 replies，0% 丢包 |

结论：拔下屏幕 `RST` 线后设备网络服务恢复稳定，进一步确认 `RST` 线接入是导致 ESP32-S3-Zero 不稳定/掉线/重启的关键变量。当前不能把 `RST=GPIO11` 作为稳定接线方案继续推进真实刷屏验收。

## 2026-07-05 RST 必要性与 3-line SPI 结论

结论：`RST` 是屏幕控制器的硬复位/唤醒控制线，不属于 SPI 数据通道；`3-line SPI` 不能屏蔽或替代 `RST` 问题。3-line/4-line SPI 只影响 `MOSI/SCK/CS/DC` 这类传输方式，不能解决屏幕 `RST` 接入后导致 ESP32-S3-Zero 不稳定的问题。

本地 Waveshare sample 显示：

- `Reset()` 会执行 `RST high -> low -> high`，用于模块复位/唤醒。
- `Sleep()` 注释说明 deep sleep 后需要 hardware reset 回到 standby。

因此，稳定量产方案仍应有可控 `RST`；但当前现场 `RST` 接入会导致开发板掉线/重启，不能继续把 `RST=GPIO11` 当稳定方案。当前临时诊断固件调整为：

- `PIN_RST=GPIO_NUM_NC`，物理 `RST` 不接。
- 跳过 `RST` GPIO self-test。
- 跳过 `reset_panel()` 硬复位脉冲。
- 跳过 `0x07 deep sleep`，避免进入只能靠硬复位唤醒的状态。
- 预期串口日志变为 `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=-1 BUSY=1 clock=500000`。

当前接线更新为：`VCC=3V3`、`GND=GND`、`DIN=GPIO4`、`CLK=GPIO5`、`CS=GPIO6`、`DC=GPIO9`、`RST=不接`、`BUSY=GPIO1`。

## 2026-07-05 RST=NC 固件验证

已将固件切换为 `RST=NC` 诊断模式：

| 检查项 | 结果 |
| --- | --- |
| 固件引脚定义 | `PIN_RST=GPIO_NUM_NC`、`EPAPER_USE_RST=0` |
| 行为调整 | 跳过 `RST` GPIO self-test；跳过 `reset_panel()` 硬复位；跳过 `0x07 deep sleep`，避免进入只能靠硬复位唤醒的状态 |
| `py -3 -m pytest tests cli/tests -q` | 通过：`18 passed in 14.16s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build` | 通过：`Project build complete`；`esp32s3_epaper.bin` size `0xcecc0`，factory partition `0x180000`，剩余 `0xb1340` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM3 flash` | 通过：识别 `ESP32-S3-PICO-1`，MAC `70:04:1d:dc:1d:cc`，写入并 hash verified |
| `ping 192.168.31.243` | 通过：3/3 replies，0% 丢包 |
| `py -3 -m epaperctl.cli discover --json --timeout 15` | 通过：发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243` |
| `test-pattern`，`RST` 物理不接且固件 `RST=NC` | 通过协议路径：返回 `{"job_id":"109234-001","state":"queued"}`，轮询 status 得到 `state=done`、`progress=100`、`error_code=null` |

当前仍缺最终人工证据：需要肉眼确认屏幕是否闪烁、刷新并显示测试图案。若屏幕没有变化，则说明无 RST 模式只能让协议任务完成，不能证明屏幕控制器真实接受刷新。

## 2026-07-05 墨水屏接反修正后恢复 RST=GPIO10

用户确认前述异常根因是墨水屏接反。基于该结论，`RST=NC` 诊断模式退出，恢复 Waveshare sample 风格的硬复位和 deep sleep：

| 项目 | 当前值 |
| --- | --- |
| 固件引脚定义 | `PIN_RST=GPIO_NUM_10`、`EPAPER_USE_RST=1` |
| 当前接线 | `VCC=3V3`、`GND=GND`、`DIN=GPIO4`、`CLK=GPIO5`、`CS=GPIO6`、`DC=GPIO9`、`RST=GPIO10`、`BUSY=GPIO1` |
| 预期串口日志 | `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 clock=500000` |

下一步需重新 build/flash，并在墨水屏方向修正后执行真实刷屏验收。

恢复 `RST=GPIO10` 后已完成重新验证：

| 检查项 | 结果 |
| --- | --- |
| `py -3 -m pytest tests cli/tests -q` | 通过：`18 passed in 14.04s` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py build` | 通过：`Project build complete`；`esp32s3_epaper.bin` size `0xcee40`，factory partition `0x180000`，剩余 `0xb11c0` |
| `. F:\esp-idf-v5.5.4\export.ps1; idf.py -p COM3 flash` | 通过：识别 `ESP32-S3-PICO-1`，MAC `70:04:1d:dc:1d:cc`，写入并 hash verified |
| `py -3 -m epaperctl.cli discover --json --timeout 15` | 通过：发现 `esp32s3-epaper-dc1dcc @ 192.168.31.243` |
| `py -3 -m epaperctl.cli status --host 192.168.31.243 --timeout 10` | 通过：返回 `state=idle` |
| `GET /api/v1/info` | 通过：返回 `type=epaper-server`、`display=waveshare-7in3f`、`busy=false` |

真实刷屏验收命令：

```powershell
.\tools\diagnose_epaper_refresh.ps1 -DurationSeconds 240
```

结果：协议、串口日志和 BUSY 活动均通过，日志路径：

```text
C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260705-184519.log
```

关键证据：

```text
test pattern start label=esp32s3-epaper-dc1dcc text=IDdc1dcc
before reset pin levels: BUSY=0 DC=1 RST=1
reset low pin levels: BUSY=0 DC=1 RST=0
after reset pin levels: BUSY=1 DC=1 RST=1
display refresh sequence start
BUSY wait done stage=power-on initial=0 final=1 waited_ms=190
BUSY became active stage=display-refresh waited_ms=0
BUSY wait done stage=display-refresh initial=0 final=1 waited_ms=20170
BUSY wait done stage=power-off initial=0 final=1 waited_ms=150
display refresh sequence done
test pattern done
```

HTTP 状态最终为 `done`，`job_id=47796-001`，`progress=100`，`error_code=null`。脚本 `Acceptance summary` 显示 refresh start/done、BUSY activity、HTTP done 均为通过。串口采集没有覆盖到 boot 阶段，因此 `Expected S3-Zero pin log seen` 为 `False`，但刷新任务内部已记录 `RST` 复位电平和 BUSY 活动，足以证明本次硬件刷屏链路在协议/电气信号层通过。

最终仍需用户肉眼确认屏幕是否显示测试图案；若肉眼确认通过，本轮 ESP32-S3-Zero 适配和真实刷屏验收即可关闭。

用户最终确认：屏幕已完成刷新。至此，ESP32-S3-Zero 适配、固件烧录、CLI 自动发现/状态、真实 `test-pattern` 刷屏、RST/BUSY 硬件信号和肉眼显示验收均通过。

## 2026-07-05 照片离线显示调优矩阵

针对 `C:\Users\WEST\Downloads\photo_2025-11-23_11-32-34.jpg` 已执行离线调优矩阵生成，本轮只生成 BMP/预览/评分报告，没有发送到 ESP32-S3-Zero，也没有触发墨水屏刷新。

新增工具：

```powershell
py -3 tools\generate_epaper_tuning_matrix.py "C:\Users\WEST\Downloads\photo_2025-11-23_11-32-34.jpg" --output-dir .\out\photo_2025-11-23_11-32-34_tuning --profile focused
```

本轮矩阵覆盖：

- 适配方式：`contain`、`cover`。
- 量化/抖动算法：`nearest`、`floyd`、`floyd-serpentine`、`false-floyd`、`jarvis`、`stucki`、`burkes`、`sierra`、`sierra-serpentine`、`sierra2`、`sierra-lite`、`atkinson`、`ordered2`、`ordered4`、`ordered4-soft`、`ordered4-strong`、`ordered8`、`ordered8-soft`。
- 图像增强参数：5 组亮度/对比度/饱和度/gamma 组合，重点覆盖原图、轻微增艳、增强对比和高饱和候选。

产物：

| 项目 | 结果 |
| --- | --- |
| 输出目录 | `out\photo_2025-11-23_11-32-34_tuning` |
| BMP 数量 | `180` |
| 三联预览数量 | `180`，每张预览从左到右为归一化原图、调参后输入、7 色转换结果 |
| Top 汇总图 | `out\photo_2025-11-23_11-32-34_tuning\top_contact_sheet.png` |
| 完整 CSV 排名 | `out\photo_2025-11-23_11-32-34_tuning\ranking.csv` |
| Markdown Top 排名 | `out\photo_2025-11-23_11-32-34_tuning\ranking.md` |
| 人工复核候选集 | `out\photo_2025-11-23_11-32-34_tuning\selected`，包含 24 组 BMP/preview 和 `selected.csv` |

客观评分靠前的候选集中在 `contain + nearest/ordered-soft`。这符合当前 7 色屏限制：原图大量蓝紫、肤色和浅色渐变无法由面板原生 7 色直接表达，RGB/Lab 误差指标会偏好少抖动、保留大块白底和蓝黑结构的结果。扩散类候选的指标更差，但可能在真实墨水屏上保留更多局部纹理；已在 `selected` 中单独保留扩散类靠前候选，建议后续从 `ranking.md` 前 12 名和 `selected.csv` 中的扩散候选各挑 2-3 张实屏测试。

新增人工上屏轮播脚本：

```powershell
.\tools\show_selected_tuning.ps1
```

行为：读取 `out\photo_2025-11-23_11-32-34_tuning\selected\selected.csv` 中的 24 张候选 BMP，按 rank 排序；每按一次回车就发送当前 BMP 到 `192.168.31.243`，等待本次刷新完成后切到下一张。发送时使用 `--fit stretch --dither none --rotate 0 --no-save-preview`，避免对已经生成的 800x480 BMP 再做裁剪、缩放或调参。输入 `q` 后回车退出。

预检命令：

```powershell
.\tools\show_selected_tuning.ps1 -DryRun
```

`-DryRun` 已验证通过：能读取 24 张候选，并只打印顺序和发送策略，不触发上屏刷新。

轮播脚本问题修复记录：用户实测发现刷新完成后仍停在第 1 张，输出中 `Send failed with exit code {"job_id": ...} ... 0`。根因是 PowerShell 函数会把子命令标准输出和显式 `return $LASTEXITCODE` 一起作为函数返回值，导致 `$exitCode` 变成“CLI 输出文本 + 0”的数组，`if ($exitCode -ne 0)` 被误判为失败，脚本按失败重试逻辑停在同一张。已修复 `tools\show_selected_tuning.ps1` 和 `tools\diagnose_epaper_refresh.ps1` 的 `Invoke-EpaperCtl`：先捕获并打印 CLI 输出，再只返回 `[int]$LASTEXITCODE`。

复核：

| 检查项 | 结果 |
| --- | --- |
| `.\tools\show_selected_tuning.ps1 -DryRun` | 通过：列出 24 张候选及各自短哈希，不触发上屏 |
| `py -3 -m pytest tests cli/tests -q` | 通过：`18 passed in 13.91s` |
