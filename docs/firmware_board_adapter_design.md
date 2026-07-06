# ESP 系列多开发板固件适配设计

## 背景

当前固件已经在 Waveshare ESP32-S3-Zero + Waveshare 7.3inch e-Paper HAT (F) 上完成真实刷屏验证。下一步目标是让同一套 e-paper Server 固件适配更多 ESP 系列开发板，尽可能做到：

- 提供开发板型号。
- 提供墨水屏连接引脚。
- 构建出可用固件。

本设计只处理 ESP-IDF 固件侧的板卡/引脚适配，不改变 Windows CLI / GUI 与设备之间的现有协议。

## 已确认现状

当前固件仍有 ESP32-S3-Zero 耦合点：

- `firmware/sdkconfig.defaults` 固定 `CONFIG_IDF_TARGET="esp32s3"`。
- `firmware/CMakeLists.txt` 工程名为 `esp32s3_epaper`。
- `firmware/components/epaper_7in3f/epaper_7in3f.c` 顶部硬编码：
  - `PIN_MOSI=GPIO4`
  - `PIN_SCK=GPIO5`
  - `PIN_CS=GPIO6`
  - `PIN_DC=GPIO9`
  - `PIN_RST=GPIO10`
  - `PIN_BUSY=GPIO1`
  - `EPAPER_USE_RST=1`
  - `SPI_CLOCK_HZ=500000`
- `epaper_7in3f.c` 固定使用 `SPI2_HOST`。
- `firmware/main/device_identity.c` 生成 `esp32s3-epaper-<mac>`。
- UDP 发现和 HTTP 状态中固定返回 `"device":"esp32s3-epaper"`。
- 使用说明和诊断脚本中固定写入 ESP32-S3-Zero 的引脚日志。

当前已验证的 ESP32-S3-Zero 接线：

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

当前已知硬件约束：

- 供电和控制引脚统一使用 `3.3V` 逻辑。
- Waveshare 7.3inch e-Paper HAT (F) 的 4-line SPI 接法不需要 `MISO`。
- `RST` 已验证需要接入，当前成功配置为 `GPIO10`。
- 当前现场约束下避免使用 `GPIO14/GPIO15/GPIO16/GPIO17/GPIO18/GPIO38/GPIO39/GPIO40/GPIO41/GPIO42/GPIO45`。
- ESP32-S3-Zero 上 `GPIO7/GPIO8` 接屏曾导致开发板无限重启，不作为该板推荐脚。

## 设计目标

- 引脚定义从 e-paper 驱动实现中移出。
- 所有板卡相关因素集中到单一板卡 manifest 文件中，构建脚本和固件头文件都从该 manifest 派生。
- 支持不同 ESP-IDF target，例如 `esp32c3`、`esp32s3`，后续可扩展到 `esp32c6`、`esp32s2` 等。
- 固件业务模块继续使用统一接口，不直接关心具体开发板。
- 构建产物的设备发现信息能反映实际芯片/板卡，而不是固定 `esp32s3-epaper`。
- 配置错误尽量在编译期暴露；无法编译期判断的风险在启动日志中明确打印。
- 保留当前 ESP32-S3-Zero 默认配置，避免破坏已经验证通过的硬件链路。

## 非目标

- 首版不做运行时换引脚。
- 首版不做 Web 配网或 GUI 改引脚。
- 首版不自动识别具体开发板型号；开发板型号由构建配置显式指定。
- 首版不为每块第三方开发板维护完整 GPIO 安全数据库，只内置少量已验证板卡和通用校验规则。
- 板卡 manifest 不保存 Wi-Fi SSID、Wi-Fi 密码、HTTP token 等敏感信息；这些继续由 `firmware/main/secrets.h` 管理。

## 推荐架构

采用“单一板卡 manifest + 生成代码”的架构。

建议文件结构：

```text
firmware/boards/
  waveshare_esp32_s3_zero_epaper_7in3f.json
  generic_esp32c3_epaper_7in3f.json
  generic_esp32s3_epaper_7in3f.json
  local/
    my_esp32c3_epaper_7in3f.json

firmware/generated/
  board_config.h
  sdkconfig.board.defaults

firmware/components/board_config/
  CMakeLists.txt
  include/board_config.h

tools/
  build_firmware.ps1
  generate_board_config.py
```

`firmware/boards/*.json` 是板卡适配的唯一人工维护入口。`firmware/generated/board_config.h`、`firmware/generated/sdkconfig.board.defaults` 由工具生成，不作为人工编辑入口。

`board_config.h` 对外只暴露稳定宏或常量，内容来自所选 manifest：

```c
#define EPAPER_BOARD_ID "waveshare_esp32_s3_zero"
#define EPAPER_CHIP_ID "esp32s3"
#define EPAPER_DEVICE_KIND "esp32s3-epaper"

#define EPAPER_PIN_MOSI GPIO_NUM_4
#define EPAPER_PIN_SCK GPIO_NUM_5
#define EPAPER_PIN_CS GPIO_NUM_6
#define EPAPER_PIN_DC GPIO_NUM_9
#define EPAPER_PIN_RST GPIO_NUM_10
#define EPAPER_PIN_BUSY GPIO_NUM_1

#define EPAPER_USE_RST 1
#define EPAPER_SPI_HOST SPI2_HOST
#define EPAPER_SPI_CLOCK_HZ 500000
```

`epaper_7in3f.c` 后续只引用 `board_config.h`，不再定义板卡引脚。

`device_identity.c` 后续使用 `EPAPER_DEVICE_KIND` 生成 ID：

```text
<device-kind>-<last6mac>
```

UDP 发现和 HTTP 状态里的 `device` 字段也改为 `EPAPER_DEVICE_KIND`。

## 单一板卡 manifest

每个板卡/接线组合用一个 JSON manifest 描述。首版选择 JSON，理由是 Python 标准库可直接解析，PowerShell 也能原生读写，适合构建脚本和测试工具共用。

示例：`firmware/boards/waveshare_esp32_s3_zero_epaper_7in3f.json`

```json
{
  "schema": 1,
  "board_id": "waveshare_esp32_s3_zero",
  "board_name": "Waveshare ESP32-S3-Zero",
  "chip": "esp32s3",
  "idf_target": "esp32s3",
  "display": {
    "id": "waveshare_7in3f",
    "name": "Waveshare 7.3inch e-Paper HAT (F)",
    "width": 800,
    "height": 480,
    "colors": 7,
    "frame_format": "epd7in3f-4bpp-packed-v1",
    "frame_bytes": 192000,
    "logic_voltage": "3.3V"
  },
  "device_identity": {
    "device_kind": "esp32s3-epaper",
    "device_id_prefix": "esp32s3-epaper",
    "default_device_name": "esp32s3-epaper"
  },
  "build": {
    "project_name": "esp_epaper",
    "flash_size": "4MB",
    "partition_table": "partitions.csv",
    "sdkconfig_defaults": {
      "CONFIG_ESPTOOLPY_FLASHSIZE_4MB": "y",
      "CONFIG_ESPTOOLPY_FLASHSIZE": "4MB",
      "CONFIG_ESP_MAIN_TASK_STACK_SIZE": 8192,
      "CONFIG_ESP_SYSTEM_EVENT_TASK_STACK_SIZE": 4096,
      "CONFIG_SPIFFS_OBJ_NAME_LEN": 32,
      "CONFIG_LOG_DEFAULT_LEVEL_INFO": "y"
    }
  },
  "console": {
    "type": "usb_serial_jtag",
    "reserved_pins": [19, 20],
    "sdkconfig_defaults": {
      "CONFIG_ESP_CONSOLE_UART_DEFAULT": "n",
      "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG": "y",
      "CONFIG_ESP_CONSOLE_SECONDARY_NONE": "y"
    }
  },
  "epaper_bus": {
    "spi_host": "SPI2_HOST",
    "spi_mode": 0,
    "spi_clock_hz": 500000,
    "miso": null,
    "max_transfer_sz": 4096,
    "control_bytewise_debug": true
  },
  "pins": {
    "mosi": 4,
    "sck": 5,
    "cs": 6,
    "dc": 9,
    "rst": 10,
    "busy": 1
  },
  "signals": {
    "rst_required": true,
    "rst_active_level": 0,
    "busy_idle_level": 1,
    "busy_active_level": 0,
    "busy_pull": "none"
  },
  "timing": {
    "reset_high_ms": 20,
    "reset_low_ms": 1,
    "after_reset_ms": 20,
    "init_busy_timeout_ms": 30000,
    "refresh_busy_timeout_ms": 180000,
    "refresh_busy_active_timeout_ms": 3000
  },
  "gpio_rules": {
    "avoid": [0, 3, 7, 8, 14, 15, 16, 17, 18, 19, 20, 21, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46],
    "avoid_reason": {
      "0": "BOOT strapping",
      "3": "ESP32-S3 strapping risk",
      "7": "现场反馈接屏会导致重启",
      "8": "现场反馈接屏会导致重启",
      "19": "USB/JTAG",
      "20": "USB/JTAG",
      "21": "板载 WS2812",
      "26-37": "flash/PSRAM related on ESP32-S3 modules",
      "43": "UART0",
      "44": "UART0",
      "45": "strapping and local avoid list",
      "46": "strapping"
    },
    "must_be_unique": true,
    "required_output": ["mosi", "sck", "cs", "dc", "rst"],
    "required_input": ["busy"]
  },
  "wiring": {
    "vcc": "3V3",
    "gnd": "GND",
    "notes": [
      "以开发板丝印 GPIO 编号为准",
      "屏幕 4-line SPI 不需要 MISO",
      "HAT VCC 接 3V3，控制信号保持 3.3V 逻辑"
    ]
  },
  "diagnostics": {
    "expected_spi_log": "SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 host=SPI2 clock=500000",
    "self_test_outputs": ["RST", "DC"],
    "busy_activity_required": true
  },
  "acceptance": {
    "required_manual_tests": ["discover", "status", "test-pattern", "clear-white", "display-photo"],
    "known_good": true
  }
}
```

### 必须纳入 manifest 的因素

板卡适配涉及的必要因素统一收敛到 manifest：

| 类别 | 字段 | 用途 |
| --- | --- | --- |
| schema | `schema` | 后续 manifest 格式升级 |
| 板卡身份 | `board_id` / `board_name` | 构建选择、日志和文档展示 |
| 芯片目标 | `chip` / `idf_target` | `idf.py set-target` 和 target 级校验 |
| 屏幕能力 | `display` | 发现协议、HTTP 校验、frame 大小 |
| 设备身份 | `device_identity` | `device_id`、`device` 字段和默认设备名 |
| 构建配置 | `build` | flash size、分区表、通用 sdkconfig defaults |
| 控制台 | `console` | USB Serial/JTAG、UART、保留诊断脚 |
| SPI 总线 | `epaper_bus` | SPI host、mode、clock、MISO 禁用、单次传输大小 |
| 连接引脚 | `pins` | MOSI/SCK/CS/DC/RST/BUSY |
| 信号语义 | `signals` | RST 是否必需、RST/BUSY 极性、BUSY pull 配置 |
| 时序 | `timing` | reset 延迟、BUSY 超时 |
| GPIO 规则 | `gpio_rules` | 禁用脚、唯一性、输入/输出能力校验 |
| 接线说明 | `wiring` | VCC/GND/逻辑电平和现场备注 |
| 诊断日志 | `diagnostics` | 串口日志匹配、自动诊断脚本期望 |
| 验收要求 | `acceptance` | 手动硬件验收项和 known-good 标记 |

明确不纳入 manifest 的因素：

- Wi-Fi SSID。
- Wi-Fi 密码。
- HTTP shared token。
- 用户给设备起的个人化名称，除非只是非敏感默认值。

## 构建模型

ESP 系列多芯片适配不能只靠引脚文件，因为 ESP-IDF target 会影响：

- 可用 GPIO 范围。
- USB/UART 控制台配置。
- SPI host 可用性。
- flash/PSRAM 相关保留脚。
- boot strapping 脚风险。
- `sdkconfig` 中的 target 专属配置。

因此构建输入至少需要两类信息：

1. ESP-IDF target：例如 `esp32s3` 或 `esp32c3`。
2. board manifest：例如 `firmware/boards/waveshare_esp32_s3_zero_epaper_7in3f.json`。

推荐首版用脚本包装构建：

```powershell
.\tools\build_firmware.ps1 -Board waveshare_esp32_s3_zero
.\tools\build_firmware.ps1 -BoardFile firmware\boards\local\my_esp32c3_epaper_7in3f.json
.\tools\build_firmware.ps1 -NewGeneric esp32c3 -Out firmware\boards\local\my_esp32c3_epaper_7in3f.json -Mosi 4 -Sck 5 -Cs 6 -Dc 9 -Rst 10 -Busy 1
```

脚本职责：

- 根据 `-Board` 或 `-BoardFile` 读取单一 manifest。
- 根据 manifest 选择 ESP-IDF target。
- 从 manifest 生成 `firmware/generated/board_config.h`。
- 从 manifest 生成 `firmware/generated/sdkconfig.board.defaults`。
- 对 manifest 做构建前校验。
- 调用 `idf.py set-target <target>`。
- 合并通用 `sdkconfig.defaults` 与 `generated/sdkconfig.board.defaults`。
- 调用 `idf.py build`。

`-NewGeneric` 只负责把命令行给出的芯片和引脚写成一个本地 manifest；之后仍然使用这个 manifest 构建，保证板卡因素最终只有一个来源。

## 编译期校验

板卡适配层至少做这些校验：

- `MOSI/SCK/CS/DC/BUSY` 必须存在。
- `RST` 在 `EPAPER_USE_RST=1` 时必须存在。
- 所有已连接引脚不能重复。
- 所有引脚必须在当前 target 的 GPIO 范围内。
- `MOSI/SCK/CS/DC/RST` 必须可输出。
- `BUSY` 必须可输入。
- SPI host 必须存在。
- `idf_target` 必须和当前 `sdkconfig` target 一致。
- manifest 中声明的 `frame_bytes` 必须等于 `width * height / 2`。
- `logic_voltage` 必须是 `3.3V`，否则构建脚本阻止构建或要求强制确认。

推荐两层校验：

- `generate_board_config.py` 读取 manifest 后做友好错误提示。
- 生成的 `board_config.h` 里保留 `_Static_assert` / `#if`，防止绕过脚本直接构建。

## 启动日志

固件启动时必须打印板卡适配信息，方便现场排障：

```text
Board config board=waveshare_esp32_s3_zero chip=esp32s3 device=esp32s3-epaper
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 host=SPI2 clock=500000
```

如果使用 generic profile，日志必须明确显示：

```text
Board config board=generic_esp32c3 source=local
```

## 文档拆分

后续文档建议这样维护：

- `docs/firmware_board_adapter_design.md`：记录多板卡适配设计和决策。
- `docs/adding_firmware_board.md`：记录新增 ESP 开发板适配的操作流程、manifest 字段检查清单、硬件验收和提升为内置 board 的规则。
- `docs/usage.md`：保留当前已验证板卡接线，并新增“选择开发板构建固件”的操作说明。
- `docs/manual_hardware_acceptance.md`：按板卡记录手动验收结果。

## 待确认问题

### Q1. 板卡/引脚配置首版采用哪种输入方式？

推荐答案：采用“内置 board manifest + 可选 generic manifest 生成”的方式。

理由：

- 已验证的 `waveshare_esp32_s3_zero` 应作为内置 manifest，保证当前成功链路不回退。
- `generic_esp32c3` / `generic_esp32s3` 允许用户提供引脚并生成本地 manifest，满足“提供开发板型号、引脚即可构建”的目标。
- 只让用户直接传 `target + pins` 容易漏掉控制台、flash 大小、USB/JTAG、保留脚等 target 级配置。
- 只维护固定板卡列表又会拖慢新开发板验证。
- 用户已补充要求“所有涉及的因素全部提取到一个单独的文件上”，因此 manifest 必须成为板卡适配的唯一人工维护入口。

结论：已确认。首版采用内置 board manifest + generic manifest 生成模式；已验证板卡使用固定 manifest，未验证开发板先生成 `firmware/boards/local/*.json`，并在该单一文件中保存 target、构建、控制台、SPI、引脚、信号、时序、GPIO 约束、接线、诊断和验收因素。

### Q2. 单一 manifest 是否使用 JSON 格式？

推荐答案：使用 JSON。

理由：

- Python 标准库可直接解析和生成，不增加构建依赖。
- PowerShell 可以用 `ConvertFrom-Json` / `ConvertTo-Json` 直接处理，适合 Windows 端脚本。
- 相比 C 头文件，JSON 能同时承载 `idf_target`、sdkconfig defaults、控制台、文档备注和验收元数据。
- 相比 YAML，JSON 不需要额外 Python 包。

建议确认后的结论写成：

结论：已确认。板卡 manifest 使用 JSON；构建脚本从 JSON 生成 `firmware/generated/board_config.h` 和 `firmware/generated/sdkconfig.board.defaults`。

### Q3. 板卡 manifest 的提交策略怎么定？

推荐答案：已验证的内置 manifest 提交仓库；本地试验 manifest 默认放 `firmware/boards/local/` 并加入 `.gitignore`；验证成功后再提升为仓库内置 manifest。

理由：

- 已验证板卡需要可复现构建，必须提交仓库。
- 新板卡调试时经常会换脚、换控制台、改 SPI host；这些中间态不应默认进入仓库。
- 本地 manifest 仍是单一文件，满足“所有涉及因素集中到一个文件”的目标。
- 验证完成后，把 `local/*.json` 移到 `firmware/boards/`，补齐 `known_good=true` 和验收记录，再提交，形成可维护的板卡库。

建议确认后的结论写成：

结论：已确认。仓库提交已验证 board manifest；`firmware/boards/local/` 用于本地试验并默认忽略；本地 manifest 通过硬件验收后才能提升为内置 manifest。

### Q4. 构建时是否允许命令行临时覆盖 manifest 里的引脚或配置？

推荐答案：不允许直接覆盖；命令行只能用于生成或修改本地 manifest，然后从该 manifest 构建。

理由：

- 用户已明确要求所有涉及因素集中到单独文件；如果允许 `-Mosi 4 -Busy 1` 直接覆盖构建，最终固件就无法只靠 manifest 复现。
- 调试中允许快速生成本地 manifest，但生成后的 JSON 必须成为唯一构建输入。
- 这样串口日志、诊断脚本、接线说明、验收记录都能引用同一份 manifest，不会出现“实际构建参数”和“文档文件”不一致。

建议确认后的结论写成：

结论：已确认。构建命令不支持临时覆盖 manifest 字段；命令行引脚参数只用于创建或更新 `firmware/boards/local/*.json`，实际 build 永远读取一个确定的 board manifest。

### Q5. manifest 字段是否允许隐式默认值？

推荐答案：板卡相关字段不允许隐式默认值；缺字段就构建失败。生成器可以提供“创建 generic manifest”的模板，但实际 build 读取的 manifest 必须完整写出所有板卡相关因素。

理由：

- 用户要求所有涉及因素集中到单独文件；如果 `spi_host`、控制台、超时、BUSY 极性、flash size 等字段缺失后由工具静默补默认值，后续很难从 manifest 判断真实固件行为。
- ESP 系列差异大，C3/S3/C6 的控制台、GPIO 能力、strapping 和保留脚不一致，隐式默认值容易在换板时制造隐藏风险。
- 完整 manifest 更适合做代码评审、硬件验收记录和问题复现。

建议确认后的结论写成：

结论：已确认。实际参与构建的 board manifest 必须完整显式声明所有板卡相关字段；构建器不对板卡因素静默填默认值，缺失或类型错误直接失败。模板生成工具可以帮助创建完整 JSON，但 build 阶段只接受完整 manifest。

### Q6. 芯片 GPIO 能力和保留脚规则放在哪里？

推荐答案：也放进同一个 board manifest。生成器只实现通用 schema 校验和简单一致性检查，不维护隐藏的 ESP 芯片 GPIO 数据库。

理由：

- 用户要求所有涉及因素集中到单独文件；如果 `esp32c3` / `esp32s3` 的 GPIO 范围、输入输出能力、strapping、USB/JTAG、UART、flash/PSRAM 保留脚藏在生成器里，manifest 仍然不是完整事实来源。
- ESP 芯片能力相对稳定，重复写入 manifest 虽然冗长，但能让每个板卡配置独立可审查、可复现。
- 后续支持新 ESP 芯片时，不必先修改生成器的内置数据库；只要 manifest 写全并通过校验即可开始试验。

建议在 manifest 增加：

```json
{
  "chip_capabilities": {
    "gpio_min": 0,
    "gpio_max": 48,
    "input_only": [],
    "output_capable": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
    "input_capable": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
    "strapping_pins": [0, 3, 45, 46],
    "usb_jtag_pins": [19, 20],
    "uart0_pins": [43, 44],
    "flash_psram_pins": [26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37],
    "available_spi_hosts": ["SPI2_HOST", "SPI3_HOST"]
  }
}
```

其中 `output_capable` / `input_capable` 应按实际目标芯片写完整列表，上面的片段只表达结构，不作为最终 S3 数据。

建议确认后的结论写成：

结论：已确认。芯片 GPIO 能力、strapping、USB/JTAG、UART、flash/PSRAM 保留脚、可用 SPI host 等校验输入也写入单一 board manifest；生成器不维护隐藏板卡/芯片数据库，只验证 manifest 内部一致性。

### Q7. 生成出来的 `board_config.h` / `sdkconfig.board.defaults` 是否提交仓库？

推荐答案：不提交生成物。仓库只提交人工维护的 board manifest 和生成器；`firmware/generated/` 作为构建产物加入 `.gitignore`。

理由：

- 用户要求单一文件作为板卡因素事实来源；提交生成物会产生 manifest 与生成物不一致的风险。
- 构建脚本每次 build 前重新生成 `board_config.h` 和 `sdkconfig.board.defaults`，可以保证固件实际使用的配置来自当前 manifest。
- CI 或本地验收可以增加“生成后 git diff 必须干净”的检查，防止生成器不稳定。
- 生成物不含敏感信息，不提交主要是为了避免事实来源分叉，而不是安全原因。

建议确认后的结论写成：

结论：已确认。`firmware/generated/` 不提交仓库，作为构建产物加入 `.gitignore`；仓库只提交 board manifest、生成器和通用固件源码。每次构建前从所选 manifest 重新生成 `board_config.h` 与 `sdkconfig.board.defaults`。

### Q8. `sdkconfig.defaults` 如何拆分？

推荐答案：拆成通用默认值 + manifest 生成的板卡默认值。

建议：

- `firmware/sdkconfig.defaults` 只保留与板卡无关的通用配置，例如分区表、主任务栈、SPIFFS 名称长度、日志等级等。
- `CONFIG_IDF_TARGET`、flash size、USB Serial/JTAG、UART 控制台等板卡/芯片相关配置从 manifest 生成到 `firmware/generated/sdkconfig.board.defaults`。
- 构建脚本用 `SDKCONFIG_DEFAULTS="sdkconfig.defaults;generated/sdkconfig.board.defaults"` 或等效方式传给 ESP-IDF。
- 现有 `firmware/sdkconfig` 属于当前本地构建状态，切换 target 或 board 时应由脚本负责清理或重新生成，避免 S3 和 C3 配置混用。

理由：

- 当前 `sdkconfig.defaults` 固定 `CONFIG_IDF_TARGET="esp32s3"` 和 USB Serial/JTAG，这会阻碍 ESP32-C3 等其他板卡构建。
- ESP-IDF target 切换不是普通宏替换，必须由构建脚本显式执行 `idf.py set-target` 并处理旧 `sdkconfig`。
- 拆分后，通用固件配置可复用，板卡差异仍由单一 manifest 派生。

建议确认后的结论写成：

结论：已确认。`firmware/sdkconfig.defaults` 只保留通用固件默认值；target、flash size、控制台等板卡相关 sdkconfig 从 manifest 生成到 `firmware/generated/sdkconfig.board.defaults`；构建脚本负责合并 defaults、执行 `idf.py set-target`，并在切换 board/target 时处理旧 `sdkconfig`。

### Q9. 多 board / target 的构建目录怎么管理？

推荐答案：每个 board 使用独立 build 目录，例如 `firmware/build/<board_id>/`。

建议：

```text
firmware/build/waveshare_esp32_s3_zero/
firmware/build/my_esp32c3_epaper/
```

构建脚本调用 ESP-IDF 时显式传入：

```powershell
idf.py -B build/<board_id> -DSDKCONFIG=build/<board_id>/sdkconfig set-target <idf_target>
idf.py -B build/<board_id> -DSDKCONFIG=build/<board_id>/sdkconfig build
```

如果 manifest 内容变化，脚本重新生成 `firmware/generated/<board_id>/board_config.h` 和 `sdkconfig.board.defaults`，并让该 build 目录引用对应 generated 目录。

理由：

- ESP-IDF 的 `sdkconfig`、CMake cache、target 配置都和芯片强相关；S3/C3 共用一个 `build/` 目录很容易产生脏状态。
- 独立 build 目录可以保留多个板卡的增量构建速度，同时避免 target 混用。
- 生成物也按 board 分目录，便于串口日志和构建产物回溯。

建议确认后的结论写成：

结论：已确认。多 board/target 使用独立构建目录 `firmware/build/<board_id>/`，生成物使用 `firmware/generated/<board_id>/`，sdkconfig 使用 `firmware/build/<board_id>/sdkconfig`；构建脚本对每个 board 显式执行 `idf.py -B build/<board_id> -DSDKCONFIG=build/<board_id>/sdkconfig set-target <idf_target>` 和 `build`，避免不同 target 共用 CMake/sdkconfig 状态。

### Q10. 生成的 `board_config.h` 如何接入固件源码？

推荐答案：生成到 `firmware/generated/<board_id>/include/board_config.h`，由构建脚本通过 CMake include path 注入；固件源码只写 `#include "board_config.h"`，不硬编码 board 路径。

建议：

```text
firmware/generated/<board_id>/
  include/
    board_config.h
  sdkconfig.board.defaults
  board_manifest.normalized.json
```

构建脚本向 ESP-IDF/CMake 传入：

```text
BOARD_GENERATED_DIR=<repo>/firmware/generated/<board_id>
```

`firmware/components/board_config/CMakeLists.txt` 从该目录导入 include path。若未传入 `BOARD_GENERATED_DIR` 或文件不存在，CMake configure 阶段直接失败。

理由：

- 固件源码保持板卡无关，只依赖稳定的 `board_config.h`。
- 同一份源码可被多个 build 目录同时构建，不需要复制或修改源码文件。
- `board_manifest.normalized.json` 记录构建时实际读取并规范化后的 manifest，便于排查“我到底用哪个文件构建”的问题；它仍是生成物，不提交仓库。

建议确认后的结论写成：

结论：已确认。`board_config.h` 生成到 `firmware/generated/<board_id>/include/`，由构建脚本通过 `BOARD_GENERATED_DIR` 注入 CMake include path；固件源码只包含稳定头文件名，不知道具体 board 文件路径。缺少生成目录或头文件时 CMake configure 直接失败。

补充结论：已确认。必须新增一份面向开发者的“新增 board 指导”，记录从创建本地 manifest、校验、构建、烧录、硬件验收到提升为内置 board 的流程。文档落点为 `docs/adding_firmware_board.md`。

### Q11. 新增 board 指导是否作为独立文档维护？

推荐答案：作为独立文档维护，并从 `docs/usage.md` 和本设计文档链接过去。

理由：

- 设计文档记录架构和决策；新增 board 指导是操作手册，应该更短、更按步骤组织。
- 新 board 调试会频繁查这份文档，独立文档比在长设计文档中翻找更直接。
- 后续可以在指导文档中加入 ESP32-C3、ESP32-S3、ESP32-C6 的板卡模板示例和验收清单，不污染设计决策记录。

建议确认后的结论写成：

结论：已确认。新增 board 指导作为 `docs/adding_firmware_board.md` 独立维护；设计文档只记录原则和链接，操作步骤、manifest 字段说明、验收流程、提升内置 board 的规则都写入该指导。

### Q12. 首版内置哪些 board manifest？

推荐答案：首版只把已实机验证的 `waveshare_esp32_s3_zero_epaper_7in3f.json` 作为 `known_good=true` 的内置 manifest；同时提供 `generic_esp32c3_epaper_7in3f.json` 和 `generic_esp32s3_epaper_7in3f.json` 作为模板，但标记为 `known_good=false`，不作为“已验证开发板”宣传。

理由：

- 当前只有 ESP32-S3-Zero 完成真实刷屏验证，应该保护为稳定基线。
- 用户原始目标包含 ESP32-C3，提供 C3 generic 模板可以支撑下一块板快速开始适配。
- generic 模板不能假装硬件已验证；它只能表达芯片能力、常见构建配置和待填接线项。
- `known_good=false` 可以让构建脚本打印警告，提醒必须完成 `docs/adding_firmware_board.md` 的硬件验收。

建议确认后的结论写成：

结论：已确认。首版内置一个已验证 manifest：`waveshare_esp32_s3_zero_epaper_7in3f.json`，`acceptance.known_good=true`；另提供 `generic_esp32c3_epaper_7in3f.json` 与 `generic_esp32s3_epaper_7in3f.json` 作为未验证模板，`acceptance.known_good=false`，构建时允许但必须提示需要硬件验收。

### Q13. `acceptance.known_good=false` 的 manifest 是否允许构建和烧录？

推荐答案：允许构建和烧录，但构建脚本必须打印明显警告；如果 manifest 里有 `acceptance.requires_ack=true`，烧录命令必须显式加确认参数。

建议：

- `build`：允许，打印 `UNVERIFIED BOARD MANIFEST` 警告。
- `flash`：默认允许未验证板卡，但打印警告。
- `flash` + `requires_ack=true`：必须加 `-AcknowledgeUnverifiedBoard`。
- `known_good=true`：不需要额外确认。

理由：

- 新 board 适配必须能实际烧录测试，否则无法完成验收。
- 但 generic 模板存在引脚不安全、控制台不匹配、屏幕无响应等风险，脚本必须让用户明确知道当前不是已验证配置。
- `requires_ack` 给高风险模板留出更强保护，例如 GPIO 信息不完整、接线命中 strapping 风险但用户仍要试验的情况。

建议确认后的结论写成：

结论：已确认。`known_good=false` manifest 允许构建和烧录以支持新板验证，但构建/烧录脚本必须明显提示未验证；若 manifest 设置 `acceptance.requires_ack=true`，烧录必须显式传入 `-AcknowledgeUnverifiedBoard`。

### Q14. 引脚命中 `gpio_rules.avoid` 时如何处理？

推荐答案：默认作为硬错误；只有 manifest 显式写入 waiver、说明原因，并设置 `acceptance.requires_ack=true` 时，才允许继续构建/烧录。

建议增加 manifest 字段：

```json
{
  "gpio_rules": {
    "avoid": [0, 3, 7, 8, 19, 20],
    "waivers": [
      {
        "pin": 3,
        "signal": "busy",
        "reason": "仅用于临时实验，确认开发板该脚未连接 strapping 外围",
        "expires": "manual-validation"
      }
    ]
  },
  "acceptance": {
    "known_good": false,
    "requires_ack": true
  }
}
```

规则：

- 引脚命中 `avoid` 且没有 waiver：`ValidateOnly` / `build` 直接失败。
- 引脚命中 `avoid` 且有 waiver：`build` 允许但打印高风险警告。
- 有 waiver 的 manifest 必须 `known_good=false`，硬件验收通过并移除 waiver 后才能提升为内置 `known_good=true`。
- 有 waiver 的 manifest 执行 `flash` 必须显式传入 `-AcknowledgeUnverifiedBoard`。

理由：

- strapping、USB/JTAG、UART0、flash/PSRAM、板载外设占用脚可能导致无法启动、无法下载、无限重启或日志消失。
- 但不同开发板对同一 GPIO 的实际外围连接不完全一致，完全禁止会阻碍实验。
- waiver 仍在单一 manifest 中，保留风险原因和临时性质，避免把危险覆盖藏在命令行里。

建议确认后的结论写成：

结论：已确认。命中 `gpio_rules.avoid` 默认硬错误；如确需实验，必须在同一 manifest 中写 `gpio_rules.waivers`、说明原因，并设置 `acceptance.requires_ack=true`。带 waiver 的 manifest 只能作为未验证配置使用，烧录必须显式确认，提升为 known-good 前必须移除 waiver。

### Q15. `RST` 是否允许不接？

推荐答案：不允许不接，`RST` 是必接信号。manifest 不提供 `rst_required=false` 或无 RST 实验配置。

规则：

- 所有 `waveshare_7in3f` board manifest 必须声明有效 `pins.rst`。
- `signals.rst_required` 固定为 `true`；如果字段存在且不是 `true`，校验失败。
- 生成的 `board_config.h` 固定生成 `EPAPER_USE_RST=1`。
- `gpio_rules.required_output` 必须包含 `rst`。
- 新增 board 指导中不提供无 RST 接法。

理由：

- 当前实机成功链路使用 `RST=GPIO10`；此前尝试屏蔽 RST 时屏幕并未刷新。
- RST 对屏幕从 deep sleep 或异常状态恢复很重要，缺失会让刷新失败更难排障。
- 多板卡适配的目标是提高成功率，不保留已知失败路径。

结论：已确认。`RST` 必须接入，不需要添加不接的配置。所有 board manifest 都必须提供有效 `pins.rst`，生成固件固定 `EPAPER_USE_RST=1`；缺失 `RST` 或声明 `rst_required=false` 直接校验失败。

### Q16. `BUSY` 极性和上下拉策略是否允许按 board 改？

推荐答案：对 Waveshare 7.3inch e-Paper HAT (F) 首版固定为 `busy_idle_level=1`、`busy_active_level=0`、`busy_pull=none`，不按 board 随意改；这些字段仍写入 manifest，但生成器按屏幕型号校验，值不匹配则失败。

规则：

- 所有 `waveshare_7in3f` board manifest 必须提供有效 `pins.busy`。
- `pins.busy` 必须是 input-capable GPIO。
- `signals.busy_idle_level` 必须为 `1`。
- `signals.busy_active_level` 必须为 `0`。
- `signals.busy_pull` 必须为 `none`。
- `gpio_rules.required_input` 必须包含 `busy`。
- 固件继续执行“先等待 BUSY 变 active，再等待回 idle”的刷新活动检测。

理由：

- 当前实机成功链路使用普通输入，不启用内部 pull-up / pull-down。
- 此前 BUSY 排障已经证明必须靠真实 BUSY 活动判断刷新，不应让不同 board 配置静默改变极性。
- 如果后续换屏幕型号，应该作为新的 display manifest/schema 分支处理，而不是让同一 7.3 寸屏的 board 配置随意改 BUSY 语义。

建议确认后的结论写成：

结论：已确认。Waveshare 7.3inch e-Paper HAT (F) 的 `BUSY` 语义首版固定为 idle 高电平、active 低电平、无内部上下拉；manifest 必须显式写出这些值，生成器按屏幕型号校验，不允许 board 随意覆盖。

### Q17. SPI 频率首版按多少写入 manifest？

推荐答案：首版固定使用当前实机验证过的 `500000 Hz`；manifest 必须显式写 `epaper_bus.spi_clock_hz=500000`。后续如要评估 `2MHz/4MHz/8MHz`，作为单独性能实验 manifest 或调优任务处理。

规则：

- `waveshare_7in3f` 的 known-good manifest 首版必须 `spi_clock_hz=500000`。
- generic 模板也默认 `500000`，保证优先稳定。
- `diagnostics.expected_spi_log` 必须和 `spi_clock_hz` 一致。
- 如果后续允许更高频率，必须先有硬件验收记录，再作为新的 known-good 配置或受控参数开放。

理由：

- 当前可用固件代码实际为 `SPI_CLOCK_HZ 500000`，`docs/usage.md` 和诊断脚本也按 `clock=500000` 验证。
- 旧设计文档中曾写 `2MHz`，但当前真实验证基线是 `500kHz`；多板卡适配应以实机成功值为准。
- 7 色屏主要耗时在屏幕刷新，SPI 从 500kHz 提升到 2MHz 对总耗时影响有限，不值得在首版牺牲稳定性。

建议确认后的结论写成：

结论：已确认。首版 board manifest 的 `epaper_bus.spi_clock_hz` 固定使用当前实机验证值 `500000`；旧设计中的 `2MHz` 不作为多板卡适配首版默认值。后续提速必须单独验证并更新验收记录。

### Q18. SPI host 如何选择和校验？

推荐答案：manifest 必须显式写 `epaper_bus.spi_host`，且该值必须出现在同一 manifest 的 `chip_capabilities.available_spi_hosts` 中；首版默认使用 `SPI2_HOST`。

规则：

- `epaper_bus.spi_host` 必填，不允许由代码默认。
- `chip_capabilities.available_spi_hosts` 必填。
- `epaper_bus.spi_host` 不在 `available_spi_hosts` 中时，校验失败。
- `board_config.h` 生成 `#define EPAPER_SPI_HOST SPI2_HOST` 这类 C 宏。
- 启动日志打印 host 名称，例如 `host=SPI2`。
- 首版不支持运行时切换 SPI host。

理由：

- 当前固件固定 `SPI2_HOST`，已在 ESP32-S3-Zero 上验证。
- ESP32-C3/S3/C6 的 SPI host 可用性不同，不能把 host 选择藏在驱动里。
- 对电子墨水屏来说，host 选择主要是引脚和外设占用问题；manifest 必须能把这个决策和 GPIO 规则一起审查。

建议确认后的结论写成：

结论：已确认。SPI host 是 board manifest 的显式字段，首版默认 `SPI2_HOST`；生成器校验该 host 必须存在于同一 manifest 的 `chip_capabilities.available_spi_hosts`，固件不做运行时 SPI host 切换。

### Q19. 控制台和下载接口如何进入 manifest？

推荐答案：控制台/下载接口作为 board manifest 的显式字段，且对应占用脚必须进入 `gpio_rules.avoid` 或 `console.reserved_pins`。首版不自动推断开发板使用 USB Serial/JTAG 还是 UART0。

建议字段：

```json
{
  "console": {
    "type": "usb_serial_jtag",
    "download": "usb_serial_jtag",
    "monitor": "usb_serial_jtag",
    "reserved_pins": [19, 20],
    "sdkconfig_defaults": {
      "CONFIG_ESP_CONSOLE_UART_DEFAULT": "n",
      "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG": "y",
      "CONFIG_ESP_CONSOLE_SECONDARY_NONE": "y"
    }
  }
}
```

UART0 开发板示意：

```json
{
  "console": {
    "type": "uart0",
    "download": "uart0",
    "monitor": "uart0",
    "reserved_pins": [43, 44],
    "sdkconfig_defaults": {
      "CONFIG_ESP_CONSOLE_UART_DEFAULT": "y",
      "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG": "n"
    }
  }
}
```

规则：

- `console.type`、`download`、`monitor` 必填。
- `console.reserved_pins` 必须加入避让校验。
- `console.sdkconfig_defaults` 从 manifest 生成到 `sdkconfig.board.defaults`。
- 如果用户把屏幕信号接到 `console.reserved_pins`，校验失败，除非走 Q14 的 waiver 机制。

理由：

- 调试 e-paper 时串口日志是关键排障手段，不能因为接屏占用日志脚导致问题不可见。
- ESP32-S3-Zero 已验证 USB Serial/JTAG；其他 ESP32-C3/S3 开发板可能通过 USB-UART 芯片接 UART0。
- 控制台和下载方式本质是板卡因素，应和引脚、保留脚一起进入单一 manifest。

建议确认后的结论写成：

结论：已确认。控制台和下载接口必须写入 board manifest；其占用脚进入 `console.reserved_pins` 并参与 `gpio_rules.avoid` 校验；相关 sdkconfig 从 manifest 生成，构建脚本不自动猜测开发板控制台类型。

### Q20. flash size 和分区表如何约束？

推荐答案：首版支持的 board manifest 要求 `build.flash_size >= 4MB`，默认使用当前 `partitions.csv`；分区表文件名必须写入 manifest。小于 4MB 的开发板不作为首版目标，除非新增并实机验证专用分区表。

规则：

- `build.flash_size` 必填。
- `build.partition_table` 必填，首版默认 `partitions.csv`。
- `build.sdkconfig_defaults` 必须包含对应 flash size 配置。
- `display.frame_bytes=192000` 时，分区表必须提供足够的 SPIFFS 空间，首版要求 SPIFFS 至少 `1MB`。
- 小于 `4MB` flash 的 manifest 校验失败，除非显式使用专用 partition table、`known_good=false`、`requires_ack=true`，并完成硬件和文件写入验收。
- 提升为 `known_good=true` 前，必须验证 `display-photo` 能完整写入 frame 并刷新。

理由：

- 当前固件依赖 SPIFFS 存储完整 `192000` 字节 frame；还需要 NVS、PHY、factory app。
- 当前已验证配置是 `4MB` flash + factory app + `1MB` SPIFFS。
- 不同 ESP 开发板 flash 容量差异很大，不能把 flash size 藏在 `sdkconfig.defaults` 里。
- 首版多板卡适配优先稳定，避免为了 2MB 小板过早压缩分区和应用体积。

建议确认后的结论写成：

结论：已确认。首版 board manifest 必须显式声明 `build.flash_size` 和 `build.partition_table`；默认要求 4MB flash，使用当前 `partitions.csv`，SPIFFS 至少 1MB。小于 4MB 的板卡不作为首版目标，除非另建专用分区表并完成未验证板卡验收。

### Q21. 多板卡下设备发现里的 `device` / `device_id` 如何命名？

推荐答案：从 manifest 的 `device_identity` 派生，不再硬编码 `esp32s3-epaper`。

规则：

- `device_identity.device_kind` 必填，格式建议 `<chip>-epaper`，例如 `esp32s3-epaper`、`esp32c3-epaper`。
- `device_identity.device_id_prefix` 必填，默认等于 `device_kind`。
- `device_id` 生成规则：`<device_id_prefix>-<last6mac>`。
- UDP 发现和 HTTP 状态的 `device` 字段使用 `device_kind`。
- `device_name` 继续来自 `secrets.h` 的 `EPAPER_DEVICE_NAME`；如果未配置，可使用 manifest 的 `default_device_name`。
- CLI/GUI 不应依赖 `device=="esp32s3-epaper"` 判断协议能力，仍应以 `type/version/display/width/height/frame_format` 为主。

理由：

- 多开发板后，`esp32s3-epaper` 不能代表 ESP32-C3 等目标。
- `device_id` 需要稳定且可区分芯片/板卡类别，方便多设备选择。
- 用户自定义设备名是部署信息，不属于 board manifest 的敏感或固定事实。

建议确认后的结论写成：

结论：已确认。设备发现中的 `device` 和 `device_id` 前缀从 board manifest 的 `device_identity` 派生；`device_id=<device_id_prefix>-<last6mac>`，`device_name` 仍优先来自 `secrets.h`，CLI/GUI 以协议字段和显示参数判断能力，不再假设固定 `esp32s3-epaper`。

### Q22. CLI / GUI 如何兼容多板卡发现？

推荐答案：CLI/GUI 的设备能力判断基于协议和屏幕字段，不基于具体 ESP 芯片型号；测试中也不应把某个现场 IP 或 `esp32s3-epaper` 当成唯一合法设备。

规则：

- 发现响应继续要求 `type=="epaper-server"`、`version==1`。
- 显示能力判断使用 `display`、`width`、`height`、`colors`、`frame_format`。
- `device` 只用于展示和设备区分，不作为是否支持刷屏的唯一判断。
- 默认设备选择仍按 `device_id` 或 `device_name`。
- CLI/GUI 文案应显示 `board_id` / `device` / `display`，帮助用户确认目标板卡。
- 自动化测试应使用构造的发现响应，不依赖固定 IP `192.168.31.243` 或固定 `esp32s3-epaper` 字符串。

理由：

- 多 ESP 板卡适配后，同一协议能力可以来自 ESP32-C3、ESP32-S3 或后续 C6。
- 工具端应面向 e-paper server 能力，而不是芯片名。
- 现场 IP 是部署状态，不属于协议或板卡适配事实。

建议确认后的结论写成：

结论：已确认。CLI/GUI 多板兼容以 `type/version/display/width/height/colors/frame_format` 判断能力，`device` 只用于展示和区分；测试不得把固定现场 IP 或 `esp32s3-epaper` 作为唯一合法设备。

### Q23. 诊断脚本如何适配多 board？

推荐答案：诊断脚本必须读取 board manifest 或 `board_manifest.normalized.json` 中的诊断字段，不再写死 S3-Zero 的引脚日志。

规则：

- `tools/diagnose_epaper_refresh.ps1` 增加 `-Board` / `-BoardFile` 参数。
- 默认 board 可以是已验证的 `waveshare_esp32_s3_zero_epaper_7in3f`，但脚本输出必须明确显示使用的 manifest。
- 期望 SPI 日志来自 `diagnostics.expected_spi_log` 或由 manifest 的 `pins` / `epaper_bus` 生成。
- `BUSY` 活动要求来自 `diagnostics.busy_activity_required`。
- 自检输出脚列表来自 `diagnostics.self_test_outputs`。
- 诊断报告中打印 board_id、idf_target、pins、spi_host、spi_clock_hz。

理由：

- 当前诊断脚本写死 `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 clock=500000`，换板后会误报。
- 多板卡调试时，诊断必须帮用户确认“固件里实际配置的引脚”和“当前接线表”一致。
- 诊断输入跟随 manifest，可避免文档、构建和排障脚本三套配置漂移。

建议确认后的结论写成：

结论：已确认。诊断脚本多板适配必须读取 board manifest 或 generated normalized manifest；引脚日志、BUSY 活动、自检输出和报告字段都从 manifest 派生，不再写死 S3-Zero 字符串。

### Q24. `.gitignore` 如何配合 board manifest 和生成物？

推荐答案：忽略本地试验 manifest、生成物和多 board build 目录；提交已验证 manifest 和模板 manifest。

建议规则：

```gitignore
firmware/boards/local/
firmware/generated/
firmware/build/
```

提交规则：

- 提交 `firmware/boards/*.json` 中已验证或明确标记为模板的 manifest。
- 不提交 `firmware/boards/local/*.json`。
- 不提交 `firmware/generated/**`。
- 不提交 `firmware/build/**`。

理由：

- `local/` 里可能包含现场临时接线和未验证 GPIO waiver，不应默认进入仓库。
- `generated/` 是从 manifest 派生的构建产物，提交会造成事实来源分叉。
- 多 board build 目录体积大且和本机 ESP-IDF 环境绑定。

建议确认后的结论写成：

结论：已确认。`.gitignore` 必须忽略 `firmware/boards/local/`、`firmware/generated/` 和 `firmware/build/`；仓库只提交已验证或明确标记模板用途的 `firmware/boards/*.json`。

### Q25. 什么时候停止设计讨论并进入实现？

推荐答案：确认到 manifest schema、生成器职责、构建脚本、固件接入、诊断脚本、文档和 gitignore 规则后即可进入实现；后续新问题在实现中作为变更记录追加。

建议首批实现范围：

- 新增 `firmware/boards/waveshare_esp32_s3_zero_epaper_7in3f.json`。
- 新增 `firmware/boards/generic_esp32c3_epaper_7in3f.json` 和 `generic_esp32s3_epaper_7in3f.json` 模板。
- 新增 `tools/generate_board_config.py`。
- 新增或改造 `tools/build_firmware.ps1`。
- 新增 `firmware/components/board_config/`。
- 改造 `epaper_7in3f.c` 使用 `board_config.h`。
- 改造 `device_identity.c`、`discovery_server.c`、`http_server.c` 使用 manifest 派生的设备字段。
- 拆分 `sdkconfig.defaults`。
- 改造 `tools/diagnose_epaper_refresh.ps1` 读取 manifest。
- 更新 `.gitignore`、`docs/usage.md`、`docs/manual_hardware_acceptance.md`。

理由：

- 当前关键设计分支已经覆盖“单一文件事实来源”的主要风险。
- 继续抽象讨论收益开始下降；实现中会暴露 CMake/ESP-IDF 细节，可以再把实际决策回写文档。

建议确认后的结论写成：

```text
结论：已确认。完成 Q25 后进入实现阶段，首批以保持 ESP32-S3-Zero 已验证功能不回退为验收底线，同时生成 C3/S3 generic 模板和新增 board 指导。
```
