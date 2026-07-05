# ESP32-S3-Zero 7.3 寸七色墨水屏刷新工具设计

## 背景

目标是做一套从 Windows 主机到 ESP32-S3-Zero 开发板的局域网刷屏工具：

- Windows 端 CLI 读取输入图片，转换成 7.3 寸七色墨水屏可显示的图像数据。
- CLI 在当前局域网内发现运行在 ESP32-S3-Zero 上的刷新 Server。
- CLI 将转换后的图像发送给 Server。
- ESP32-S3 Server 接收图像后刷新 Waveshare 7.3inch e-Paper HAT (F)。

相关资料：

- ESP32-S3-Zero 开发板官方文档：https://docs.waveshare.net/ESP32-S3-Zero
- Waveshare 7.3inch e-Paper HAT (F) Manual：https://www.waveshare.net/wiki/7.3inch_e-Paper_HAT_(F)_Manual
- 当前工程样例驱动：`sample/epd7in3f`
- 当前工程图片转换工具：`tools/ConverTo7c_bmp/convert.py`

## 已确认硬件与图像事实

- 屏幕分辨率：`800 x 480`。
- 屏幕颜色：黑、白、绿、蓝、红、黄、橙，共 7 色。
- Waveshare 驱动中的颜色索引：
  - `0x0` black
  - `0x1` white
  - `0x2` green
  - `0x3` blue
  - `0x4` red
  - `0x5` yellow
  - `0x6` orange
  - `0x7` clean/unavailable
- 屏幕传输格式：每像素 4 bit，每字节包含横向相邻两个像素：`(left_color << 4) | right_color`。
- 单帧原始刷屏负载大小：`800 * 480 / 2 = 192000` 字节。
- 样例驱动调用 `SendCommand(0x10)` 后按行发送 `height * width / 2` 字节，再执行 `DISPLAY_REFRESH`。
- 电子墨水屏刷新慢，Server 同一时刻只允许一个刷屏任务。

## 总体架构

推荐先做三层：

1. 图像转换层：Windows CLI 内置多种量化和抖动算法，输出标准 7 色 BMP，同时可输出屏幕原始 packed frame。
2. 局域网传输层：CLI 自动发现 Server，完成握手、上传、校验和触发刷新。
3. ESP32-S3 固件层：提供设备发现接口、上传接口、状态接口和刷屏执行器。

## 工程目录结构

首版按以下目录组织：

```text
cli/        Windows CLI，Python + Pillow
firmware/   ESP-IDF 固件工程
docs/       设计文档、协议说明、接线说明
sample/     保留 Waveshare Arduino sample 作为驱动移植参考
tools/      保留现有转换工具，后续可被 cli 吸收或废弃
```

目录边界：

- `cli/` 独立管理 Python 依赖、CLI 入口和 PyInstaller 打包配置。
- `firmware/` 是完整 ESP-IDF 工程，包含 `CMakeLists.txt`、`main/`、`components/`、`partitions.csv` 和 `sdkconfig.defaults`。
- `firmware/main/secrets.h.example` 提供 Wi-Fi、token、device name 示例；真实 `secrets.h` 只保存在本地，不提交仓库。
- `docs/` 存放设计文档、协议说明和接线说明。
- `docs/usage.md` 存放面向使用者的构建、烧录、接线、CLI 使用和常见错误排查步骤。
- `docs/protocol.md` 存放 CLI 和固件共同遵守的 UDP/HTTP 协议契约。
- `docs/implementation_plan.md` 存放后续编码阶段的任务拆分、文件落点和验收标准。
- `sample/` 不参与固件构建，只作为 Waveshare 初始化序列、颜色编码和刷屏流程参考。
- `tools/` 保留原始转换工具，首版 CLI 可以吸收其中的调色板和尺寸处理逻辑。

首版推荐数据流：

```text
input image
  -> normalize orientation/resize/crop
  -> quantize to 7-color palette
  -> write preview BMP on Windows
  -> pack to 4bpp frame bytes
  -> discover ESP32-S3 Server
  -> upload frame
  -> ESP32-S3 refresh e-paper
```

## Windows CLI 设计

推荐 CLI 名称：`epaperctl`。

首版命令：

```text
epaperctl convert <input> [--out <bmp>] [--fit contain|cover|stretch] [--dither none|floyd|atkinson|ordered|sierra] [--rotate auto|0|90|180|270] [--brightness <float>] [--contrast <float>] [--saturation <float>] [--gamma <float>]
epaperctl send <bmp-or-image> [--host <ip>] [--dither ...] [--fit ...] [--brightness <float>] [--contrast <float>] [--saturation <float>] [--gamma <float>]
epaperctl discover
epaperctl status [--host <ip>]
epaperctl config set-default --device <device_id-or-name>
epaperctl clear [--host <ip>] [--color white|black]
epaperctl test-pattern [--host <ip>]
```

推荐首版行为：

- `send` 可以直接接受普通图片；如果输入不是合规 7 色 BMP，则先自动转换。
- 每次转换默认输出 7 色 BMP 和 side-by-side PNG 对比图，便于人工确认颜色效果。
- `send` 默认也保留当次转换产物；输出目录为输入文件同目录，或由 `--output-dir` 指定；可用 `--no-save-preview` 关闭保存。
- 转换产物默认命名：`<stem>.epaper-800x480.<fit>.<dither>.bmp` 与 `<stem>.epaper-800x480.<fit>.<dither>.preview.png`；默认覆盖同名文件，`--unique` 时追加时间戳。
- 实际上传给 ESP32-S3 的数据使用 packed frame bytes，不直接上传 BMP 文件，避免固件解析 BMP 的复杂度和 RAM 压力。
- `--host` 存在时跳过自动发现。
- 自动发现到多台设备时，`send` 默认失败并列出候选设备，要求用户通过 `--host` 或 `--device` 指定目标。
- 用户可通过 `epaperctl config set-default --device <device_id-or-name>` 显式保存默认设备；多设备发现时优先匹配默认设备，默认设备不在线则失败并列出在线设备。
- CLI token 来源优先级：命令行参数 `--token` > 环境变量 `EPAPER_AUTH_TOKEN` > 本地配置文件 `%USERPROFILE%\.epaperctl\config.json`。
- CLI 支持图像预处理参数：`--brightness`、`--contrast`、`--saturation`、`--gamma`，默认均为 `1.0`。
- 设备端固定横屏 `800x480`；CLI 通过 `--rotate auto|0|90|180|270` 处理输入方向，最终始终生成横屏 frame。

### 转换算法

必须支持：

- `none`：最近色，无抖动，适合图标、文字、UI 截图。
- `floyd`：Floyd-Steinberg，适合照片，作为默认算法。
- `ordered`：有序 Bayer 抖动，输出稳定，适合低噪声海报。

建议后续支持：

- `atkinson`：视觉更轻，适合浅色照片。
- `sierra` 或 `burkes`：用于对比 Floyd-Steinberg 的照片效果。

颜色距离推荐：

- 不使用简单 RGB 欧氏距离作为唯一标准。
- 首版实现 sRGB -> XYZ -> CIE Lab，并使用 Delta E 作为最近色判断基础。
- 抖动算法在 Lab/Delta E 量化基础上工作，避免只依赖 Pillow 固定 palette 的默认量化。
- 对误差扩散算法，最近色判断使用 Lab/Delta E，误差扩散在线性 RGB 空间执行。
- 首版内置默认屏幕目标调色板：black `#000000`、white `#ffffff`、green `#00ff00`、blue `#0000ff`、red `#ff0000`、yellow `#ffff00`、orange `#ff8000`。
- CLI 支持从配置文件加载自定义目标调色板，用于后续按实拍显色校准。

## 设备发现设计

推荐首版使用 UDP 广播发现，理由是 Windows CLI 实现简单，不强依赖 mDNS 在 Windows 网络环境下的可用性。

发现协议草案：

- UDP 端口：`47373`。
- CLI 广播：`EPAPER_DISCOVER_V1`。
- 发现接口不鉴权，仅返回设备元信息和状态摘要，不暴露 token，不执行任何刷屏动作。
- ESP32-S3 回复 JSON：

```json
{
  "type": "epaper-server",
  "version": 1,
  "device_id": "esp32s3-epaper-a1b2c3",
  "device_name": "living-room-frame",
  "device": "esp32s3-epaper",
  "display": "waveshare-7in3f",
  "width": 800,
  "height": 480,
  "colors": 7,
  "http": 47374,
  "busy": false
}
```

## 传输协议设计

推荐首版使用 HTTP，ESP32-S3 作为 HTTP Server。

接口草案：

- `GET /api/v1/status`：返回 Wi-Fi、屏幕、刷屏任务状态；只读接口首版不需要 token。
- `POST /api/v1/frame`：上传 packed frame bytes，只保存，不立即刷新。
- `POST /api/v1/refresh`：触发刷新最近上传的 frame。
- `POST /api/v1/display`：上传并刷新，CLI 默认用这个接口；首版采用异步任务模型。
- `POST /api/v1/clear`：调试/维护用清屏接口，不作为 `display` 的默认前置步骤。
- `POST /api/v1/test-pattern`：调试/维护用测试图案接口，由固件生成测试 frame 并刷新。

`POST /api/v1/display` 请求头建议：

```text
Content-Type: application/octet-stream
X-Epaper-Width: 800
X-Epaper-Height: 480
X-Epaper-Format: epd7in3f-4bpp-packed-v1
X-Epaper-Sha256: <hex>
X-Epaper-Token: <token>
```

Server 验证：

- 长度必须等于 `192000`。
- 宽高必须等于 `800 x 480`。
- SHA-256 匹配后才开始刷新。
- `X-Epaper-Token` 必须匹配固件编译期配置的 shared token。
- 正在刷新时返回 `409 busy`。
- 接收和校验成功后返回 `202 Accepted` 与 `job_id`，后台执行刷屏；CLI 轮询状态直到完成。
- 设备正在上传、排队或刷新时，新 `display` 请求直接返回 `409 busy`，不排队、不覆盖。

状态响应草案：

```json
{
  "state": "idle",
  "job_id": "20260704-153012-001",
  "progress": 0,
  "error_code": null,
  "error_message": null
}
```

状态规则：

- `state` 取值：`idle`、`uploading`、`queued`、`refreshing`、`done`、`error`。
- `progress` 首版只做粗粒度表达：上传时按接收字节计算；刷新时可固定为 `0` 或 `null` 并依赖 `state=refreshing`。
- `done` / `error` 保留最近一次任务结果，下一次上传开始后覆盖。

错误码：

| HTTP | `error_code` | 含义 |
| --- | --- | --- |
| `400` | `invalid_size` | 上传长度不是 `192000` 字节 |
| `400` | `invalid_format` | 宽高或格式头不匹配 |
| `400` | `hash_mismatch` | SHA-256 校验失败 |
| `401` | `auth_failed` | token 缺失或错误 |
| `409` | `busy` | 设备正在上传或刷新 |
| `500` | `spiffs_write_failed` | 写入临时 frame 文件失败 |
| `500` | `epaper_init_failed` | 墨水屏初始化失败 |
| `500` | `epaper_refresh_failed` | 墨水屏刷新失败 |
| `500` | `internal_error` | 未分类内部错误 |

## ESP32-S3 固件设计

首版固件直接基于 ESP-IDF 实现。当前 `sample/epd7in3f` 是 Arduino 驱动，作为 Waveshare 初始化序列、命令流程、颜色编码和传输格式的参考，不作为固件框架基线。

固件模块：

- `wifi_config`：连接局域网 Wi-Fi，首版可写入编译期配置，后续再做配置门户。
- `auth_config`：编译期配置 shared token，用于保护上传和刷新接口。
- `device_identity`：使用 MAC 派生稳定 `device_id`，并允许编译期配置友好的 `device_name`。
- `discovery_server`：UDP 广播发现响应。
- `http_server`：基于 ESP-IDF HTTP Server 接收状态查询和图像上传。
- `frame_store`：接收 192000 字节图像并写入 SPIFFS 临时文件，刷屏时按块读取并流式发送给墨水屏。
- `epaper_display`：将 Waveshare sample 中的初始化序列和刷屏命令移植为 ESP-IDF 组件，使用 `spi_master` 和 GPIO API。
- `refresh_task`：FreeRTOS 后台任务，负责异步读取临时帧文件并刷新墨水屏。
- `status`：维护 idle/uploading/queued/refreshing/done/error 状态。
- `logging`：保留 ESP-IDF UART 日志，默认 `INFO` 级别，覆盖启动、联网、发现、HTTP、上传、SPIFFS 和屏幕刷新错误。
- 固件启动时不自动初始化或刷新墨水屏；屏幕动作仅由 `display`、`clear` 或测试图案命令触发。

首版刷新流程：

```text
HTTP receive frame
  -> stream to SPIFFS temp file
  -> validate size/hash
  -> create async refresh job and mark busy
  -> epd.Init()
  -> stream temp frame file to e-paper RAM
  -> epd.Sleep()
  -> mark idle
```

刷新策略：

- `display/send` 不自动清屏，直接发送完整 `800x480` frame 并刷新。
- 清屏和测试图案只作为独立维护动作，由 `epaperctl clear` / `epaperctl test-pattern` 或对应 HTTP 接口触发。
- 测试图案内容：7 色横向色块、黑色边框、四角方向标记、中心短设备标识。
- 所有 `BUSY` 等待必须设置超时；初始化/上电等待建议 `30s`，刷新等待建议 `180s`。超时后进入 `error` 状态，并在 `error_message` 中记录阶段。
- SPI 首版频率使用 `2MHz`，沿用 Waveshare sample 的保守设置；后续稳定后再评估 `4MHz/8MHz`。

## IO 接线建议

Waveshare 7.3inch e-Paper HAT (F) 使用 SPI，屏幕侧 8PIN 接口为：

| 墨水屏接口 | 含义 | ESP32-S3-Zero 推荐 GPIO |
| --- | --- | --- |
| `VCC` | 供电 | `3V3` |
| `GND` | 地 | `GND` |
| `DIN` | SPI MOSI | `GPIO4` |
| `CLK` | SPI SCK | `GPIO5` |
| `CS` | SPI CS | `GPIO6` |
| `DC` | 数据/命令选择 | `GPIO9` |
| `RST` | 复位 | `GPIO10` |
| `BUSY` | 忙信号输入 | `GPIO1` |

接线原则：

- 以 ESP32-S3-Zero 丝印上的 GPIO 编号为准，不按 Arduino D 编号猜测。
- 避开 `GPIO0` BOOT、`GPIO21` 板载 WS2812、`GPIO43/GPIO44` UART0。
- 继续避开 `GPIO0/GPIO3/GPIO45/GPIO46` strapping、`GPIO19/GPIO20` USB/JTAG、`GPIO26~GPIO37` flash/PSRAM 相关脚。
- 按现场约束额外避开 `GPIO14/GPIO15/GPIO16/GPIO17/GPIO18/GPIO38/GPIO39/GPIO40/GPIO41/GPIO42/GPIO45`。
- 现场反馈 `GPIO7/GPIO8` 接屏会导致开发板无限重启，本轮也不作为推荐脚或候选脚。
- HAT `VCC` 接 `3V3`，保持供电和控制引脚均为 3.3V 逻辑。
- `sample/epd7in3f/epdif.h` 是 Arduino sample 的参考实现，ESP-IDF 固件移植时应改为上表映射，并在 `spi_bus_config_t` / `spi_device_interface_config_t` 中显式配置 `MOSI/SCLK/CS`，避免默认引脚和接线不一致。

## 当前推荐技术取舍

- CLI 语言：Python 首版最合适，因为现有 `convert.py` 已经基于 Pillow；后续如需单文件 exe，可用 PyInstaller 打包。
- 固件框架：ESP-IDF。Waveshare Arduino sample 仅作为驱动移植参考。
- 上传格式：上传 packed frame，不上传 BMP。
- 发现协议：UDP broadcast 首版，mDNS 作为后续增强。
- 刷新模型：异步任务模型。HTTP 上传完成后返回 `job_id`，CLI 轮询状态直到刷新完成。
- 刷新范围：首版只支持全屏 `800x480` 刷新，不支持局部刷新。
- 分区表：首版不支持 OTA，包含 `nvs`、`phy_init`、`factory`、`spiffs`；SPIFFS 建议 `1MB`。

## 实现顺序

1. 先做 `cli/` 图像转换核心和单元测试：尺寸适配、palette、Lab/Delta E、抖动、packed frame。
2. 再做 `firmware/` ESP-IDF 工程骨架、SPIFFS、日志、`secrets.h`、UDP/HTTP 空接口。
3. 再移植 e-paper 驱动，实现 `clear` 和 `test-pattern`，先用硬件验证接线、SPI、BUSY 和颜色顺序。
4. 最后打通 `display` 上传、SPIFFS 临时文件、异步刷新和 CLI `send`。

## 测试策略

- CLI 必须有单元测试，覆盖尺寸适配、7 色 palette、Lab/Delta E 最近色、抖动、packed frame 编码、BMP 和 preview 产物生成。
- 固件协议和纯逻辑尽量做 host-side 或 ESP-IDF 组件测试。
- 真实刷屏作为手动硬件验证，不纳入自动化测试。

CLI 自动化测试至少覆盖：

- `cover` / `contain` 尺寸适配。
- 7 色 palette 映射。
- Lab/Delta E 最近色。
- packed frame 两像素一字节编码。
- BMP 和 side-by-side preview 文件生成。

固件手动验证至少覆盖：

- `test-pattern` 正常显示。
- `clear` 正常显示。
- `discover` 能找到设备。
- `status` 状态正确。
- `send` 后屏幕显示目标图片。
- BUSY 断线或屏幕断电时能超时。

## 待确认问题

### Q1. 首版是否接受 Python CLI + PyInstaller 打包为 Windows exe？

推荐答案：接受。

理由：当前转换工具已经是 Python/Pillow，继续使用 Python 可以最快得到高质量颜色量化、预览 BMP、局域网发现和 HTTP 上传。等协议和效果稳定后，再考虑用 Go/Rust 重写成纯原生 exe。

结论：已确认。首版 Windows CLI 使用 Python + Pillow 实现，并保留 PyInstaller 打包为 Windows exe 的路径。

### Q2. Wi-Fi 凭据如何配置？

推荐答案：首版使用固件编译期配置，后续再加入串口或 AP 配网。

结论：已确认。首版固件使用编译期 Wi-Fi 配置，例如提供 `wifi_secrets.h.example`，本地复制为不提交的 `wifi_secrets.h` 后填写 SSID 和密码；AP 配网或串口配网作为后续增强。

### Q3. CLI 上传给 Server 的格式是 BMP 还是 packed frame？

推荐答案：packed frame，同时本地保留 BMP 预览。

结论：已确认。CLI 上传给 ESP32-S3 Server 的主数据格式为 `epd7in3f-4bpp-packed-v1` packed frame bytes；Windows 本地仍输出并保留 7 色 BMP 预览文件，便于人工确认转换效果。

### Q4. 默认颜色优化目标是照片还是 UI/文字？

推荐答案：默认照片优先，另提供 `--dither none` 和 `--fit contain` 给文字/UI 场景。

结论：已确认。CLI 默认以照片/插画颜色还原为优化目标，默认启用照片友好的量化和抖动策略；UI 截图、文字、图标等场景通过显式参数切换到更干净的无抖动或有序抖动模式。

### Q5. 默认缩放裁切策略是铺满屏幕还是保全整图？

推荐答案：默认使用 `cover` 铺满屏幕，允许裁掉边缘；另提供 `contain` 保全整图并用白边补齐。

结论：已确认。CLI 默认使用 `cover` 铺满 `800x480` 屏幕，适合照片/插画展示；`contain` 作为显式选项，用于截图、二维码、海报、文字等必须保全内容的场景。

### Q6. 上传并刷新接口是同步等待刷完，还是异步返回任务 ID？

推荐答案：首版使用异步任务模型。`POST /api/v1/display` 完成接收和校验后立即返回 `202 Accepted` 与 `job_id`，ESP32-S3 后台执行刷屏；CLI 自动轮询 `GET /api/v1/status` 或 `GET /api/v1/jobs/<job_id>` 显示进度。

结论：已确认。首版传输接口采用异步任务模型，避免 7 色屏长时间刷新导致 HTTP 长连接超时；CLI 在上传后通过状态接口轮询刷新进度和结果。

### Q7. ESP32-S3 接收后的帧数据保存在 RAM 还是 flash 文件中？

推荐答案：首版保存到 SPIFFS 临时文件，并改造屏幕驱动支持按块读取、流式发送给墨水屏。

理由：单帧 packed frame 为 `192000` 字节，固件在 Wi-Fi、HTTP Server、文件系统和刷新任务同时存在时仍应避免长期占用大块 RAM。把整帧写入文件再流式刷屏更稳定，也契合异步任务模型。代价是偶发写 flash，但刷屏工具不是高频写入场景，可以接受。

结论：已确认。首版固件将接收到的 packed frame 写入 SPIFFS 临时文件，刷新任务按块读取文件并流式发送给墨水屏，不把完整 192000 字节帧长期保存在 RAM。

### Q8. 固件首版使用 Arduino for ESP32 还是 ESP-IDF？

推荐答案：原推荐为 Arduino for ESP32，用户决策为直接使用 ESP-IDF。

理由：ESP-IDF 前期需要移植 Waveshare sample 中的初始化序列和 SPI/GPIO 访问层，但可以更直接地控制 FreeRTOS 任务、HTTP Server、UDP 发现、文件系统、分区表、日志和后续 OTA。

结论：已确认。首版固件直接基于 ESP-IDF；`sample/epd7in3f` 作为驱动移植参考，不引入 Arduino 运行时。

### Q9. ESP-IDF 下帧临时文件系统用 SPIFFS 还是 LittleFS？

推荐答案：SPIFFS。

理由：ESP-IDF 原生集成成熟，配置和分区表更直接；首版只需要写入一个 `192000` 字节临时帧文件，不依赖目录、断电恢复或复杂文件语义。LittleFS 可以作为后续替换项。

结论：已确认。首版使用 SPIFFS 存储上传后的临时 frame 文件。

### Q10. 工程目录如何组织？

推荐答案：使用 `cli/`、`firmware/`、`docs/`、`sample/`、`tools/` 的分层结构。

理由：ESP-IDF 工程和 Python CLI 构建体系差异很大，分目录可以避免依赖、构建文件和产物互相污染；现有 sample 和 tools 保留为参考与迁移来源。

结论：已确认。首版按推荐目录结构组织工程。

### Q11. 局域网刷屏接口是否需要认证？

推荐答案：首版加入简单 shared token。

理由：UDP 发现可以公开，但上传和刷新屏幕不应允许同一局域网内任意设备触发。shared token 不追求强安全，主要用于防误刷和挡住普通扫描/误调用，实现成本低。

结论：已确认。固件编译期配置 `EPAPER_AUTH_TOKEN`，CLI 通过参数、环境变量或本地配置传入，并在 HTTP 请求头 `X-Epaper-Token` 中携带；上传、刷新等写接口必须校验 token。

### Q12. UDP 发现接口是否也要鉴权？

推荐答案：发现不鉴权，写接口鉴权。

理由：UDP 发现只返回设备类型、IP/端口、屏幕尺寸和 busy 状态，不暴露 token，也不允许执行动作。这样 CLI 可以自动找到设备；真正有副作用的上传、刷新接口再校验 token。

结论：已确认。UDP 发现接口不鉴权；HTTP 上传、刷新等写接口必须鉴权。

### Q13. `GET /api/v1/status` 这类只读状态接口是否需要 token？

推荐答案：首版不需要 token。

理由：状态接口只返回 `idle/uploading/queued/refreshing/done/error`、当前 `job_id`、错误摘要、固件版本、屏幕尺寸、可用存储等诊断信息，不返回 Wi-Fi 密码或 token。这样 CLI 在没有 token 或 token 错误时也能提示“发现设备但认证失败”，排障更直接。

结论：已确认。只读状态接口首版不鉴权；上传、刷新等写接口继续要求 `X-Epaper-Token`。

### Q14. CLI 获取 token 的优先级怎么定？

推荐答案：命令行参数 `--token` > 环境变量 `EPAPER_AUTH_TOKEN` > 本地配置文件 `%USERPROFILE%\.epaperctl\config.json`。

理由：命令行参数适合一次性覆盖，环境变量适合脚本和自动化，本地配置适合日常使用。token 不写入项目仓库配置。

结论：已确认。CLI 按上述优先级读取 token。

### Q15. 多设备发现时 CLI 默认怎么处理？

推荐答案：默认失败并列出设备，让用户用 `--host` 或 `--device` 指定。

理由：自动选择第一台设备可能刷错屏；显式选择目标更稳。后续可支持在本地配置文件里保存默认设备。

结论：已确认。局域网发现多台 e-paper Server 时，CLI 不自动选择目标。

### Q16. 设备身份 `device_id` 怎么生成？

推荐答案：默认使用 ESP32-S3 MAC 派生稳定 ID，例如 `esp32s3-epaper-<last6mac>`；同时允许编译期配置一个更友好的 `EPAPER_DEVICE_NAME`。

理由：MAC 派生 ID 稳定且无需用户配置；友好名称适合多设备人工识别。

结论：已确认。UDP 发现返回 `device_id` 和 `device_name`；CLI 支持用 `--device` 按 `device_id` 或 `device_name` 选择目标。

### Q17. 是否允许 CLI 保存默认设备？

推荐答案：允许，但必须显式设置。

理由：多设备场景下不应自动猜目标；显式保存默认设备可以减少日常命令参数，同时避免误刷。

结论：已确认。CLI 支持 `epaperctl config set-default --device <device_id-or-name>`；默认设备不在线时命令失败并列出在线设备。

### Q18. 首版图像颜色匹配是否直接实现 CIE Lab / Delta E？

推荐答案：实现。

理由：7 色屏颜色极少，RGB 最近色容易让橙/黄/红、蓝/黑、绿/白边界不稳定。Windows 端处理 `800x480` 图像的计算量可接受。

结论：已确认。首版 CLI 实现 sRGB -> XYZ -> CIE Lab，并用 Delta E 进行最近色匹配；Pillow 固定 palette 默认量化只能作为参考或 fallback。

### Q19. 7 色目标调色板怎么定？

推荐答案：首版内置默认屏幕调色板，同时允许配置覆盖。

理由：默认调色板可直接来自当前工具和 sample 的理想色，保证开箱可用；真实电子墨水屏显色和理想 RGB 存在偏差，配置覆盖能支持后续用实拍校准。

结论：已确认。CLI 内置默认 7 色调色板，并支持从本地配置加载自定义 palette。

### Q20. 误差扩散抖动的误差空间选哪里？

推荐答案：量化判断用 Lab/Delta E，误差扩散在线性 RGB 空间做。

理由：Lab 适合判断人眼最近色，但直接在 Lab 扩散误差更容易出现色偏；线性 RGB 误差扩散更常规、实现更可控。

结论：已确认。每个像素带累计误差后用 Lab/Delta E 选择最近屏幕色，再把“原线性 RGB - 目标线性 RGB”的误差按抖动权重扩散给邻居。

### Q21. CLI 首版是否提供图像预处理参数？

推荐答案：提供，但默认不主动改变输入风格。

理由：7 色电子墨水屏实际颜色偏暗、色域窄，照片经常需要用户手动调亮或增强对比；自动增强会降低可预期性。

结论：已确认。CLI 提供 `--brightness`、`--contrast`、`--saturation`、`--gamma`，默认值均为 `1.0`。

### Q22. 转换预览输出做多复杂？

推荐答案：默认输出 7 色 BMP 和 side-by-side PNG 对比图。

理由：BMP 是刷屏真实输入的可视化，side-by-side PNG 能直接比较原始缩放图和 7 色转换结果，便于调色和抖动迭代；首版不做 HTML 报告或 GUI。

结论：已确认。CLI 每次转换默认生成 7 色 BMP 与对比 PNG；参数可覆盖输出路径或关闭对比图。

### Q23. `send` 命令是否默认也保留转换产物？

推荐答案：默认保留。

理由：刷屏失败或效果不好时，需要回看当次实际上传的内容；保留 BMP 和对比 PNG 有利于调参和排障。

结论：已确认。`send` 默认保留转换产物，输出到输入图片同目录或 `--output-dir` 指定目录；可用 `--no-save-preview` 关闭。

### Q24. 转换产物文件命名规则怎么定？

推荐答案：`<stem>.epaper-800x480.<fit>.<dither>.bmp` 与 `<stem>.epaper-800x480.<fit>.<dither>.preview.png`。

理由：文件名包含尺寸、fit 和 dither，便于回看参数；默认覆盖避免目录堆积，`--unique` 满足保留历史的需求。

结论：已确认。默认覆盖同名产物；`--unique` 时追加时间戳。

### Q25. `send` 是否需要 `--dry-run`？

推荐答案：原推荐为需要，但用户决策为不需要。

理由：首版保持 CLI 命令面更小；转换可通过 `epaperctl convert` 单独验证，发现和状态可通过 `epaperctl discover` / `epaperctl status` 单独验证。

结论：已确认。首版不实现 `send --dry-run`。

### Q26. 固件是否需要 OTA 更新能力？

推荐答案：原推荐为预留分区但不实现 OTA，用户决策为不需要 OTA。

理由：首版聚焦刷屏链路，分区只服务 app、NVS 和 SPIFFS；后续如果确实需要 OTA，再调整分区表和更新流程。

结论：已确认。首版不实现 OTA，也不为 OTA 预留分区。

### Q27. ESP-IDF 固件的分区表怎么定？

推荐答案：

```csv
# Name,   Type, SubType, Offset,   Size
nvs,      data, nvs,     0x9000,   0x6000
phy_init, data, phy,     0xf000,   0x1000
factory,  app,  factory, 0x10000,  0x180000
spiffs,   data, spiffs,  ,         0x100000
```

理由：首版不需要 OTA；SPIFFS 至少需要容纳 `192000` 字节 frame，给 `1MB` 便于保存临时 frame 和少量状态文件。factory app 大小后续按实际编译产物调整。

结论：已确认。首版使用 factory app + NVS + PHY + 1MB SPIFFS 的简单分区结构。

### Q28. 设备正在上传或刷屏时，新 `display` 请求怎么处理？

推荐答案：直接拒绝，返回 `409 busy`。

理由：电子墨水屏刷屏慢，frame 临时文件只有一个；排队会增加状态复杂度，覆盖会引入竞态和误刷风险。

结论：已确认。首版不排队、不覆盖；CLI 收到 `409` 后显示当前 `job_id/status`。

### Q29. 任务状态字段怎么定义？

推荐答案：使用 `state`、`job_id`、`progress`、`error_code`、`error_message`。

理由：字段足够支持 CLI 轮询和排障，同时避免首版实现复杂的刷屏百分比估算。

结论：已确认。`progress` 首版只在上传阶段精确，刷新阶段只显示 `refreshing` 状态；最近一次 `done/error` 结果保留到下一次任务开始。

### Q30. 首版错误码集合怎么定？

推荐答案：`auth_failed`、`busy`、`invalid_size`、`invalid_format`、`hash_mismatch`、`spiffs_write_failed`、`epaper_init_failed`、`epaper_refresh_failed`、`internal_error`。

理由：覆盖首版主要失败点，CLI 可以给出明确提示，不需要一开始做过细分类。

结论：已确认。错误码和 HTTP 状态映射按协议表执行。

### Q31. 每次刷新前是否自动清屏？

推荐答案：不自动清屏。

理由：上传的是完整屏幕帧，额外 `Clear(WHITE)` 会多一次慢刷新，增加等待时间和屏幕损耗。

结论：已确认。`send/display` 不做默认清屏；清屏作为独立调试/维护命令。

### Q32. 首版是否支持局部刷新？

推荐答案：不支持，首版只做全屏刷新。

理由：当前需求是图片刷屏工具，上传格式也是完整 `800x480` frame；局部刷新会引入坐标、裁剪、颜色残影和协议复杂度。

结论：已确认。首版只支持完整 `800x480` frame 全屏刷新。

### Q33. 屏幕方向怎么处理？

推荐答案：设备端固定横屏 `800x480`，CLI 负责旋转和适配。

理由：旋转属于 PC 端图像处理职责；设备端固定一种 frame 格式更简单、更稳定。

结论：已确认。CLI 支持 `--rotate auto|0|90|180|270`，默认 `auto`；最终上传格式始终为横屏 `800x480` packed frame。

### Q34. ESP-IDF 固件里的 Wi-Fi/token/device_name 配置怎么放？

推荐答案：使用本地 `firmware/main/secrets.h`，仓库只提交 `firmware/main/secrets.h.example`。

示例：

```c
#define EPAPER_WIFI_SSID "..."
#define EPAPER_WIFI_PASSWORD "..."
#define EPAPER_AUTH_TOKEN "..."
#define EPAPER_DEVICE_NAME "living-room-frame"
```

理由：比 `menuconfig` 更直观，符合首版编译期配置决策；同时避免敏感信息进入仓库。

结论：已确认。首版使用 `secrets.h` 本地编译期配置，不走配网或 menuconfig。

### Q35. 固件串口日志怎么定？

推荐答案：保留 ESP-IDF UART 日志，默认 `INFO` 级别。

理由：首版调试会涉及接线、Wi-Fi、SPI、BUSY 卡住等问题，串口日志是最低成本的排障手段。

结论：已确认。日志覆盖 boot/version、Wi-Fi IP、UDP/HTTP Server、上传字节数、hash 校验、job 状态、SPIFFS 错误、墨水屏初始化和刷新错误。

### Q36. 墨水屏 `BUSY` 等待是否必须有超时？

推荐答案：必须有超时。

理由：接线错误、屏幕未供电、BUSY 极性错误时，刷新任务不能永久卡死。

结论：已确认。所有 `BUSY` 等待设置超时；初始化/上电等待建议 `30s`，刷新等待建议 `180s`；超时后进入 `error` 状态并返回 `epaper_init_failed` 或 `epaper_refresh_failed`。

### Q37. SPI 频率怎么定？

推荐答案：首版沿用 sample 的 `2MHz`。

理由：首版重点是稳定打通 ESP-IDF 移植、接线、上传和刷新链路；`2MHz` 对 192KB frame 传输时间不是主要瓶颈，真正耗时在墨水屏刷新。

结论：已确认。首版 SPI 频率为 `2MHz`；后续稳定后再评估 `4MHz/8MHz`。

### Q38. 固件启动时是否自动初始化/刷新屏幕做自检？

推荐答案：不自动刷新屏幕。

理由：电子墨水屏刷新慢且有寿命/残影成本，每次上电自动刷屏会干扰使用。

结论：已确认。启动时只初始化 Wi-Fi、UDP、HTTP、SPIFFS 和状态；屏幕动作等收到 `display`、`clear` 或测试图案命令时再执行。

### Q39. 首版是否提供测试图案命令？

推荐答案：提供 `epaperctl test-pattern`。

理由：硬件调试阶段需要快速验证 SPI、BUSY/RST/DC/CS、7 色编码顺序和屏幕方向；由固件端生成测试 frame，成本不高。

结论：已确认。首版提供 `epaperctl test-pattern` 和 `POST /api/v1/test-pattern`。

### Q40. 测试图案具体画什么？

推荐答案：7 色横向色块 + 黑色边框 + 四角角标 + 中心短设备标识。

理由：色块验证颜色编码，边框验证裁切和全屏范围，角标验证方向，中心标记验证当前设备。

结论：已确认。测试图案由固件端生成，内容覆盖颜色、方向、裁切和设备识别。

### Q41. 实现顺序怎么排？

推荐答案：先 CLI 转换和测试，再固件骨架，再驱动/测试图案，最后网络上传刷屏闭环。

理由：先用测试图案隔离硬件接线问题，再接网络上传，调试路径最短。

结论：已确认。按“CLI 转换 -> ESP-IDF 骨架 -> e-paper 驱动测试图案 -> display 上传刷新闭环”的顺序实现。

### Q42. 自动化测试策略怎么定？

推荐答案：CLI 必须有单元测试；固件协议和纯逻辑尽量测试；真实刷屏手动硬件验证。

理由：图像转换和协议打包适合自动化；屏幕刷新依赖真实硬件、接线和显示效果，首版以手动验证为准。

结论：已确认。按上述测试策略执行。

### Q43. 构建和使用说明放哪里？

推荐答案：单独建 `docs/usage.md`。

理由：设计文档保存架构和决策；使用说明面向实际操作，单独维护更清晰。

结论：已确认。`docs/usage.md` 用于记录硬件接线、ESP-IDF 准备、`secrets.h`、构建烧录、CLI 安装和常见错误排查。

### Q44. 是否需要单独的协议文档 `docs/protocol.md`？

推荐答案：需要。

理由：设计文档记录决策过程，协议文档作为 CLI 和固件共同遵守的稳定契约，避免实现时从长设计文档中翻找细节。

结论：已确认。新增 `docs/protocol.md`，记录 UDP 发现、HTTP API、请求头、状态 JSON、错误码、packed frame 格式和认证规则。

### Q45. 是否需要单独的实现计划文档 `docs/implementation_plan.md`？

推荐答案：需要。

理由：设计文档记录决策，协议文档记录接口契约，实现计划记录后续编码阶段的任务顺序、文件落点和验收标准，便于按小步骤推进。

结论：已确认。新增 `docs/implementation_plan.md`。

## 未决风险

- 7 色屏实际显色和 RGB 调色板不完全一致，需要用实拍样张调校目标调色板。
- 接收 192000 字节 frame 时必须确认可用 heap；如不稳定，需改成分块接收并边收边送屏或写入 flash/文件系统。
- 刷屏过程中 HTTP 请求可能超时，CLI 需要可查询状态，而不是只依赖单个长连接。
- 网络发现可能被 Windows 防火墙或路由器隔离，需要支持 `--host` 手动指定。
