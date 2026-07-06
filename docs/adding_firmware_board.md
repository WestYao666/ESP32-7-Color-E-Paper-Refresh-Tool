# 新增 ESP 开发板适配指导

本文说明如何为固件新增一个 ESP 系列开发板适配。目标是让一个 board manifest 成为该板卡/接线组合的唯一事实来源：提供开发板型号和完整板卡因素后，即可构建出可验证的固件。

## 核心原则

- 每个开发板/接线组合对应一个 JSON manifest。
- 实际参与构建的 manifest 必须完整，缺字段或类型错误直接失败。
- 构建命令不允许临时覆盖 manifest 字段；命令行参数只能用于创建或更新本地 manifest。
- `firmware/generated/` 是构建产物，不提交仓库。
- Wi-Fi SSID、Wi-Fi 密码、HTTP token 不写入 board manifest，继续由 `firmware/main/secrets.h` 管理。
- Waveshare 7.3inch e-Paper HAT (F) 的 `RST` 必须接入；新增 board 不提供无 RST 配置。

## 文件位置

推荐路径：

```text
firmware/boards/
  waveshare_esp32_s3_zero_epaper_7in3f.json
  generic_esp32c3_epaper_7in3f.json
  generic_esp32s3_epaper_7in3f.json
  local/
    my_board_epaper_7in3f.json
```

规则：

- `firmware/boards/*.json`：仓库内置、已验证 board manifest。
- `firmware/boards/local/*.json`：本地试验 manifest，默认忽略。
- 本地 manifest 通过硬件验收后，才提升为内置 manifest。

## 新增流程

1. 确认芯片和开发板资料。

   至少确认 `idf_target`、flash size、下载/日志串口方式、可用 GPIO、strapping 引脚、USB/JTAG 引脚、UART0 引脚、flash/PSRAM 保留脚。

2. 创建本地 manifest。

   首版推荐从相近模板复制到 `firmware/boards/local/`，或由构建脚本生成 generic manifest 后再人工补齐。

   ```powershell
   .\tools\build_firmware.ps1 -NewGeneric esp32c3 -Out firmware\boards\local\my_esp32c3_epaper_7in3f.json
   ```

3. 填完整 board manifest。

   必填类别包括：

   - `schema`
   - `board_id` / `board_name`
   - `chip` / `idf_target`
   - `display`
   - `device_identity`
   - `build`
   - `console`
   - `epaper_bus`
   - `pins`
   - `signals`
   - `timing`
   - `chip_capabilities`
   - `gpio_rules`
   - `wiring`
   - `diagnostics`
   - `acceptance`

4. 校验 manifest。

   ```powershell
   .\tools\build_firmware.ps1 -BoardFile firmware\boards\local\my_esp32c3_epaper_7in3f.json -ValidateOnly
   ```

   校验必须覆盖：

   - 字段完整性。
   - `frame_bytes == width * height / 2`。
   - 引脚不重复。
   - 引脚在当前芯片 GPIO 范围内。
   - 输出信号使用 output-capable GPIO。
   - `RST` 存在、可输出，且 `signals.rst_required=true`。
   - `BUSY` 使用 input-capable GPIO。
   - 已选引脚没有命中 manifest 中的禁用脚。
   - `epaper_bus.spi_host` 存在于 `chip_capabilities.available_spi_hosts`。
   - `logic_voltage` 为 `3.3V`。

5. 构建固件。

   ```powershell
   .\tools\build_firmware.ps1 -BoardFile firmware\boards\local\my_esp32c3_epaper_7in3f.json
   ```

   构建脚本应生成：

   ```text
   firmware/generated/<board_id>/include/board_config.h
   firmware/generated/<board_id>/sdkconfig.board.defaults
   firmware/generated/<board_id>/board_manifest.normalized.json
   firmware/build/<board_id>/
   ```

6. 烧录并查看启动日志。

   必须确认日志中出现类似内容：

   ```text
   Board config board=<board_id> chip=<idf_target> device=<device_kind>
   SPI ready MOSI=<n> SCK=<n> CS=<n> DC=<n> RST=<n> BUSY=<n> host=<spi_host> clock=<hz>
   ```

7. 执行硬件验收。

   至少执行：

   - `discover`
   - `status`
   - `test-pattern`
   - `clear-white`
   - `display-photo`

   每一步都要记录到 `docs/manual_hardware_acceptance.md`。

8. 提升为内置 board。

   满足以下条件后，才把 manifest 从 `firmware/boards/local/` 移到 `firmware/boards/`：

   - 完成硬件验收。
   - manifest 中 `acceptance.known_good=true`。
   - `docs/manual_hardware_acceptance.md` 有对应记录。
   - `docs/usage.md` 新增该板卡接线表。
   - 构建和基础测试通过。

## Manifest 字段检查清单

新增 board 时逐项检查：

| 字段 | 检查点 |
| --- | --- |
| `board_id` | 小写、稳定、可作为目录名 |
| `idf_target` | 与 ESP-IDF target 完全一致，例如 `esp32c3` |
| `display.frame_bytes` | 7.3 寸七色屏固定为 `192000` |
| `device_identity.device_kind` | 反映芯片/设备类型，例如 `esp32c3-epaper` |
| `build.flash_size` | 与开发板 flash 容量一致 |
| `console.type` | 与开发板实际日志/下载方式一致 |
| `epaper_bus.spi_host` | 当前芯片支持且未被其它外设占用 |
| `epaper_bus.spi_clock_hz` | 首版保守值，优先稳定 |
| `pins` | 与真实接线一致 |
| `signals.rst_required` | 必须为 `true`，不支持无 RST 配置 |
| `signals.busy_pull` | 当前成功链路为 `none` |
| `timing` | 沿用已验证超时，除非新硬件需要调整 |
| `chip_capabilities` | 写完整芯片 GPIO 能力和保留脚 |
| `gpio_rules.avoid` | 合并芯片保留脚、开发板占用脚和现场禁用脚 |
| `diagnostics.expected_spi_log` | 与 manifest 引脚一致 |
| `acceptance.required_manual_tests` | 至少包含本文硬件验收项 |

## 常见错误

- 只改 `pins`，忘记改 `diagnostics.expected_spi_log`。
- 切换 ESP32-C3 / ESP32-S3 后复用旧 `firmware/build`，导致 target 脏状态。
- 把 USB/JTAG 或 UART0 日志脚拿去接屏，导致下载、日志或启动异常。
- 把 strapping 引脚接到屏幕控制信号，导致上电启动模式异常。
- 省略 `RST` 接线；当前项目要求 `RST` 必接，不支持无 RST 固件配置。
- 使用 5V 给 HAT 供电但控制信号仍是 3.3V，造成电平不一致风险；当前项目统一要求 HAT `VCC=3V3`。
- 本地试验 manifest 未经过验收就提升为内置 board。
