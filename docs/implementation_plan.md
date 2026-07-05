# ESP32-S3-Zero E-Paper Refresh Tool Implementation Plan

本文记录首版实现拆分、文件落点和验收标准。

## Phase 1: CLI 图像转换核心

目标：先在 PC 端稳定生成屏幕可用的 7 色 BMP、side-by-side preview PNG 和 packed frame bytes。

建议文件：

```text
cli/
  pyproject.toml
  epaperctl/
    __init__.py
    cli.py
    image_convert.py
    palette.py
    frame.py
    preview.py
  tests/
    test_image_convert.py
    test_palette.py
    test_frame.py
```

任务：

- 实现默认 7 色 palette 和可配置 palette。
- 实现 sRGB -> XYZ -> Lab 和 Delta E 最近色。
- 实现 `none`、`floyd`、`ordered`，预留 `atkinson`、`sierra`。
- 实现 `cover`、`contain`、`stretch`。
- 实现 `--brightness`、`--contrast`、`--saturation`、`--gamma`。
- 实现 packed frame 编码：两像素一字节，高 4 bit 为左像素。
- 实现 BMP 输出和默认 side-by-side preview PNG。
- 实现 `epaperctl convert`。

验收：

- 单元测试覆盖尺寸适配、palette、Lab/Delta E、frame packing 和输出产物。
- 输入任意常见图片后生成 `800x480` 7 色 BMP、preview PNG 和 `192000` 字节 frame。

## Phase 2: ESP-IDF 固件骨架

目标：建立可构建、可烧录、可联网、可发现、可查询状态的 ESP-IDF 工程。

建议文件：

```text
firmware/
  CMakeLists.txt
  partitions.csv
  sdkconfig.defaults
  main/
    CMakeLists.txt
    app_main.c
    secrets.h.example
    wifi_config.c/.h
    auth_config.c/.h
    device_identity.c/.h
    status.c/.h
    discovery_server.c/.h
    http_server.c/.h
    frame_store.c/.h
```

任务：

- 创建 ESP-IDF `esp32s3` 工程。
- 添加 `nvs`、`phy_init`、`factory`、`spiffs` 分区表。
- 添加 `secrets.h.example`，本地 `secrets.h` 不提交。
- 初始化 Wi-Fi station。
- 挂载 SPIFFS。
- 实现 `device_id` MAC 派生和 `device_name`。
- 实现 UDP discovery。
- 实现 `GET /api/v1/status`。
- 实现写接口 token 校验框架。

验收：

- `idf.py build` 通过。
- 串口显示 Wi-Fi IP、UDP/HTTP 启动日志。
- `epaperctl discover` 能发现设备。
- `GET /api/v1/status` 返回 JSON。

## Phase 3: E-Paper 驱动移植和硬件验证

目标：在 ESP-IDF 下完成 Waveshare 7.3F 初始化序列、SPI/GPIO 访问、清屏和测试图案。

建议文件：

```text
firmware/components/epaper_7in3f/
  CMakeLists.txt
  include/epaper_7in3f.h
  epaper_7in3f.c
```

任务：

- 从 `sample/epd7in3f` 移植初始化命令序列和颜色索引。
- 使用 ESP-IDF `spi_master`，SPI 频率首版 `2MHz`。
- 使用当前 ESP32-S3-Zero GPIO 映射：MOSI `GPIO4`、SCK `GPIO5`、CS `GPIO6`、DC `GPIO9`、RST `GPIO10`、BUSY `GPIO1`。该映射避开 `GPIO0` BOOT、`GPIO21` WS2812、`GPIO43/GPIO44` UART0、`GPIO19/GPIO20` USB/JTAG、`GPIO45/GPIO46` strapping、flash/PSRAM 相关脚，以及现场要求避开的 `GPIO7/8/14/15/16/17/18/38/39/40/41/42/45`。此前 `RST` 接入导致不稳定的判断来自墨水屏接反状态，当前已恢复硬复位和 deep sleep。
- 为所有 BUSY wait 添加超时。
- 实现 `POST /api/v1/clear`。
- 实现 `POST /api/v1/test-pattern`，测试图案包含 7 色块、边框、四角标记和中心短设备标识。
- 实现 `epaperctl clear` 和 `epaperctl test-pattern`。

验收：

- `test-pattern` 能在屏幕上显示正确颜色、方向和边框。
- `clear --color white` 能清屏。
- BUSY 断线或屏幕断电时不会永久卡死，状态变为 `error`。

## Phase 4: 上传、SPIFFS 临时文件和异步刷新

目标：打通 `epaperctl send image.jpg` 到屏幕刷新的端到端流程。

任务：

- CLI 实现 UDP discovery、默认设备选择、token 读取优先级、HTTP client。
- CLI 实现 `status`、`send`、`config set-default`。
- 固件实现 `POST /api/v1/display`：
  - 校验 token。
  - 校验请求头。
  - 流式写入 SPIFFS 临时文件。
  - 计算并校验 SHA-256。
  - 返回 `202 Accepted` 和 `job_id`。
- 固件实现 `refresh_task`：
  - 按块读取 SPIFFS frame。
  - 流式发送给 e-paper RAM。
  - 执行刷新并更新状态。
- 忙碌时返回 `409 busy`。
- CLI 上传后轮询状态直到 `done/error`。

验收：

- `epaperctl send image.jpg` 能生成 BMP/preview，发现设备，上传 frame，并刷新屏幕。
- token 错误返回 `401 auth_failed`。
- 多设备发现时默认失败并列出设备。
- 忙碌时返回 `409 busy`。
- hash 错误、尺寸错误能返回明确错误码。

## Phase 5: 文档和打包

目标：补齐使用说明和 Windows CLI 打包。

任务：

- 更新 `docs/usage.md` 为真实命令。
- 更新 `docs/protocol.md` 为实现后的最终字段。
- 添加 PyInstaller 打包配置。
- 记录 Windows 防火墙、串口日志、BUSY 超时等排障步骤。

验收：

- 新环境能按 `docs/usage.md` 完成构建、烧录和刷屏。
- Windows exe 可运行 `discover/status/convert/send/test-pattern`。
