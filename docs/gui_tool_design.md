# Python GUI Tool Design

日期：2026-07-05

本文记录 Windows 端 Python GUI 工具的设计决策。GUI 的目标是覆盖当前 `epaperctl` CLI 能力，并为图片转换、预览、设备发现、发送刷新和调优流程提供更直观的操作界面。

## 已确认决策

### GUI 技术栈

结论：使用 `PySide6 / Qt for Python`。

理由：

- 目标平台首先是 Windows 桌面，Qt 更适合图片预览、参数面板、设备列表、后台任务和状态展示。
- 相比 Tkinter，PySide6 的控件、布局、异步任务和后续界面扩展更稳。
- 相比 Web UI，PySide6 不需要额外启动本地 Web 服务或依赖浏览器运行态。
- 后续可用 PyInstaller 打包成 Windows `.exe`。

当前实现原则：

- GUI 直接复用 `epaperctl` Python 模块，不通过 subprocess 调用 `epaperctl` CLI。
- 首版为单窗口桌面工具。
- 首版支持源码运行，后续再补 Windows exe 打包。

### 首版产品定位

结论：首版做单窗口完整工作台，主流程围绕单张图片转换、预览并发送上屏。

首版窗口结构：

- 左侧：图片选择、原图预览、转换后预览。
- 右侧：转换参数、设备连接状态、操作按钮。
- 底部：任务状态、刷新进度、运行日志。

首版覆盖当前 CLI 的核心能力：

- `discover`：发现局域网设备。
- `status`：读取设备状态。
- `convert`：把图片转换为 7 色 BMP/frame 并生成预览。
- `send`：发送图片或已转换 BMP 到设备并等待刷新完成。
- `clear`：清屏。
- `test-pattern`：触发测试图案。
- `config`：保存默认设备和 token。

批量调优矩阵不作为首屏主流程，只作为高级功能入口。首屏优先保证“选图 -> 调参数 -> 看预览 -> 上屏验证”的短路径。

### 预览刷新交互

结论：参数变化后自动防抖刷新预览，但上屏必须由用户手动点击触发。

交互规则：

- 选择图片后立即生成默认预览。
- 调整 `fit`、`dither`、亮度、对比度、饱和度、gamma 等参数后，延迟约 `300-500ms` 自动重新转换预览。
- 亮度、对比度、饱和度、gamma 使用滑动条调整，范围为 `0.50-1.50`，界面显示当前数值。
- 转换在后台线程执行，避免阻塞 Qt 主线程。
- 转换期间禁用“发送到屏幕”按钮，或明确标记当前预览已过期。
- 只有点击“发送到屏幕”才会真实刷新墨水屏。

理由：

- 自动预览能提高调参效率。
- 墨水屏刷新慢且有等待成本，不能随参数变化自动上屏。

### 输入模式

结论：GUI 同时支持普通图片转换模式和已转换 BMP 直发模式。

普通图片转换模式：

- 输入类型：`JPG`、`PNG`、`WebP` 等 Pillow 可读取的普通图片。
- 行为：按当前 `fit`、`dither`、亮度、对比度、饱和度、gamma、palette 等参数转换为 800x480 七色图。
- UI：参数控件可编辑，预览随参数变化自动刷新。

已转换 BMP 直发模式：

- 输入类型：已生成的 `800x480` BMP 候选图。
- 行为：默认识别为成品图，不再二次调参；发送时等价于 CLI `--fit stretch --dither none --rotate 0`。
- UI：显示“已转换 BMP 模式”，转换参数控件禁用或标记为不生效。
- 用途：支持现有调优候选 BMP 的快速上屏复测，避免二次转换改变结果。

### 设备发现与选择

结论：支持自动发现；只发现一台设备时自动选中；发现多台时由用户选择；发现失败时保留手动 IP 输入。

启动行为：

- GUI 启动后自动执行一次 `discover`。
- 如果发现 1 台设备，自动选中并读取 `status`。
- 如果发现多台设备，在设备列表中展示 `device_name`、`device_id`、IP、HTTP 端口、busy 状态，由用户选择。
- 如果没有发现设备，显示未连接状态，并允许用户手动输入 IP。

设备区操作：

- 重新扫描。
- 读取状态。
- 设为默认设备。
- 手动输入 IP 并连接。

实现原则：

- 直接复用 `epaperctl.network.discover()`、`select_device()`、`status()` 等模块函数。
- 继续保留现有 UDP discovery + HTTP `/api/v1/info` fallback 逻辑。
- 手动 IP 是 discovery 失败或局域网广播异常时的兜底路径。
- Windows 下 discovery fallback 需要调用 `powershell`、`ipconfig`、`arp` 等系统命令；GUI 必须以无窗口方式启动这些子进程，避免 windowed/onefile 运行时短暂弹出控制台窗口。

### Token 管理

结论：GUI 支持输入和保存 token，默认隐藏显示；保存位置沿用 `%USERPROFILE%\.epaperctl\config.json`，与 CLI 共用。

UI 规则：

- token 输入框默认使用密码模式隐藏。
- 提供“显示/隐藏 token”切换按钮。
- 提供保存 token 的明确操作，例如“保存到本机配置”按钮或复选框。
- 发送、清屏、测试图案等需要鉴权的操作都从当前输入框或已保存配置读取 token。

保存策略：

- 复用 `epaperctl.config.load_config()` 和 `save_config()`。
- 保存到现有 CLI 配置文件 `%USERPROFILE%\.epaperctl\config.json`。
- 不写入项目目录。
- 不写入 docs、日志、预览文件或调试输出。
- 环境变量 `EPAPER_AUTH_TOKEN` 仍可作为运行时来源，但 GUI 持久化时使用 config 文件。

错误处理：

- 收到 `401 auth_failed` 时，明确提示 token 不匹配或未授权。
- 聚焦 token 输入框，方便用户修正。
- 日志中不打印 token 原文。

### 转换算法范围

结论：首版主界面只暴露当前 CLI 的稳定 5 种算法；高级调优面板再暴露扩展算法。

主界面算法：

- `none`
- `floyd`
- `ordered`
- `atkinson`
- `sierra`

理由：这些算法已经由 `epaperctl.image_convert` 正式支持，并纳入现有 CLI 参数和测试范围。

高级调优算法：

- `nearest`
- `floyd-serpentine`
- `false-floyd`
- `jarvis`
- `stucki`
- `burkes`
- `sierra2`
- `sierra-lite`
- `ordered2`
- `ordered4`
- `ordered4-soft`
- `ordered4-strong`
- `ordered8`
- `ordered8-soft`
- `ordered8-strong`

高级调优工作流：

- 从当前图片和参数预设生成候选集。
- 输出 BMP、预览、评分 CSV/Markdown。
- 生成结果可通过已转换 BMP 直发模式逐张上屏验证。
- 扩展算法先作为高级功能，不强行纳入主界面的普通发送路径。

### 转换产物保存策略

结论：GUI 默认保存转换产物，包括 BMP、preview 和 metadata；同时提供“仅预览/发送不落盘”的临时模式。

默认输出目录：

```text
out/gui/<input-stem>/<timestamp>/
```

默认保存文件：

```text
converted.bmp
preview.png
metadata.json
```

`metadata.json` 至少记录：

- 输入文件路径。
- 输入模式：普通图片转换或已转换 BMP 直发。
- 转换参数：`fit`、`dither`、`rotate`、`brightness`、`contrast`、`saturation`、`gamma`、palette。
- 生成时间。
- GUI/CLI 工具版本或项目版本。
- 目标设备：host、port、device_id、device_name。
- 发送结果：job_id、最终 state、progress、error_code、error_message。

理由：

- 默认保存便于回看和复测屏幕上显示的参数组合。
- metadata 能把“上屏效果”和“转换参数/目标设备/刷新结果”关联起来。
- 临时模式用于快速预览或避免输出目录膨胀。

### 发送与并发策略

结论：不允许并发刷新。发送、清屏、测试图案期间，设备进入 GUI 侧 busy 状态，阻止新的设备写操作；但本地图片选择、参数调整和预览转换仍可继续。

设备 busy 期间禁用：

- 发送到屏幕。
- 清屏。
- 测试图案。
- 切换目标设备后立即发送。

设备 busy 期间允许：

- 选择下一张图片。
- 调整转换参数。
- 生成本地预览。
- 查看日志。
- 读取 `status`。

实现规则：

- 设备写操作通过单一后台任务队列或互斥状态控制。
- 收到固件 `409 busy` 时，GUI 显示设备忙并继续轮询状态。
- 后台刷新完成后更新按钮状态、进度、metadata 和日志。

理由：

- 固件已有 busy/409 保护，但 GUI 应提前避免误操作。
- 墨水屏刷新耗时较长，不能锁死整个 GUI；用户应能在刷新期间准备下一张图。

### 候选集轮播与直接上屏

结论：GUI 需要内置候选集轮播/对比上屏模式，并支持选择目标图片直接上屏。

候选集来源：

- 包含 `selected.csv` 的调优候选目录。
- 普通图片目录或 BMP 目录。
- 高级调优功能生成的候选输出目录。

候选集 UI：

- 列表展示候选序号、rank、score、fit、dither、亮度、对比度、饱和度、gamma、文件名、短 hash。
- 展示候选缩略图或 preview。
- 当前选中项在列表和预览中高亮。

操作：

- “发送当前”：把当前选中的候选图直接上屏。
- “下一张并发送”：切到下一张并发送。
- 支持键盘 `Enter` 发送下一张。
- 支持双击或选中某张候选后直接上屏，不强制按顺序轮播。
- 支持跳过、回到上一张、重新发送当前张。

记录：

- 每次发送记录候选编号、rank、score、短 hash、文件路径、job_id、最终状态、错误信息。
- 后续可扩展用户备注、主观评分和“收藏/淘汰”标记。

发送规则：

- 已转换 `800x480` BMP 候选默认走直发模式，不二次调参。
- 普通图片候选仍可先按当前参数转换，再发送。

### 错误诊断边界

结论：首版 GUI 内置操作级错误诊断，不内置串口硬件诊断、固件烧录或 Wi-Fi 配置修改。

首版 GUI 需要识别并友好提示：

- 发现不到设备。
- 手动 IP 连接超时或拒绝连接。
- `401 auth_failed`。
- `409 busy`。
- 刷新等待超时。
- `epaper_refresh_failed`。
- 图片格式不支持。
- 已转换 BMP 尺寸或模式不合法。
- token 缺失。
- 输出目录不可写。

首版 GUI 不内置：

- 打开 COM 口采集串口。
- 解析 `RST` / `BUSY` / `SPI` 诊断日志。
- ESP-IDF build/flash/monitor。
- 修改固件 Wi-Fi 配置。
- 硬件接线向导的实时引脚检测。

辅助入口：

- GUI 可提供“打开使用说明”和“复制诊断命令”的入口。
- 硬件排障仍使用 `tools\diagnose_epaper_refresh.ps1`、`docs\usage.md`、`docs\manual_hardware_acceptance.md` 和 ESP-IDF 工具。

### 打包策略

结论：首版直接提供 Windows `onefile` 打包。

运行与打包目标：

- 开发阶段仍支持源码运行，便于调试。
- 首个交付包使用 PyInstaller `onefile`，产物为单个 Windows `.exe`。
- 打包内容包含 PySide6/Qt 运行时、Pillow、`epaperctl` 模块和 GUI 模块。

风险与约束：

- PySide6 `onefile` 体积会较大，启动时需要解包，启动速度可能慢于源码运行和 `onedir`。
- 需要显式验证 Qt platform plugin、image plugin 和 Pillow 依赖是否被正确打包。
- `onefile` 不应把用户 token、`firmware/main/secrets.h`、输出图片或本地配置打进 exe。
- 用户配置仍保存在 `%USERPROFILE%\.epaperctl\config.json`。

验收要求：

- 在未安装项目源码的 Windows 环境中运行 exe。
- 能启动 GUI、打开图片、生成预览、发现设备、发送刷新。
- token 保存和读取仍使用用户目录配置。

### 源码布局

结论：GUI 源码放在现有 `cli` Python 包内，作为 `epaperctl.gui` 子包。

入口：

```text
py -3 -m epaperctl.gui
```

建议目录结构：

```text
cli/epaperctl/gui/
  __main__.py
  app.py
  main_window.py
  workers.py
  models.py
  widgets/
```

职责：

- `__main__.py`：模块入口。
- `app.py`：创建 `QApplication`，加载全局配置和样式。
- `main_window.py`：主窗口布局、信号连接和页面状态。
- `workers.py`：后台任务，包括转换、发现、状态轮询、发送刷新。
- `models.py`：设备、转换参数、候选项、任务状态等 UI 数据模型。
- `widgets/`：预览控件、参数面板、设备面板、候选集列表等可复用控件。

理由：

- GUI 可直接复用 `epaperctl.image_convert`、`network`、`config`、`palette` 等模块。
- packaging/import 关系更简单。
- PyInstaller 可以从同一个 Python package 收集 CLI 与 GUI 依赖。

### 界面语言

结论：首版 GUI 固定中文界面，暂不做完整 i18n。

实现约束：

- 所有用户可见文本使用中文。
- 代码内部尽量集中管理界面文案，避免散落在复杂逻辑中。
- 暂不引入 Qt translation、`.ts/.qm` 翻译文件或多语言切换 UI。
- 后续如需要英文界面，再基于集中后的文案做 i18n。

理由：

- 当前使用者、项目文档和排障流程均以中文为主。
- 首版重点是完成稳定的图片刷新工作流，不增加多语言系统复杂度。

### 高级调优矩阵

结论：高级调优首版提供 profile 预设，并支持任意配置 brightness/contrast/saturation/gamma 列表。

高级调优入口：

- 使用当前图片或重新选择图片。
- 选择 profile：`focused` / `wide`。
- 可编辑四类参数列表：
  - brightness 列表。
  - contrast 列表。
  - saturation 列表。
  - gamma 列表。
- 点击“生成候选”后输出 BMP、preview、`ranking.csv`、`ranking.md`。
- 生成完成后自动打开候选集模式。

参数列表规则：

- UI 使用逗号分隔或多行输入，例如 `0.95, 1.0, 1.05`。
- 输入必须解析为正浮点数。
- GUI 在生成前显示预计候选数量，避免无意生成过大的矩阵。
- 超过阈值时要求二次确认；阈值初定为 `200` 张候选。

暂不做：

- 任意添加/删除算法。
- 自定义评分公式。
- 并行任务调度配置。

理由：

- profile 保持算法集合可控，降低首版复杂度。
- 亮度/对比度/饱和度/gamma 是当前最需要快速试错的参数，允许用户自定义列表可以覆盖更多照片风格。

### Palette 设置

结论：GUI 首版支持自定义 palette JSON，但放在高级设置中；默认使用 Waveshare 7 色 palette。

默认行为：

- 使用 `epaperctl.palette.DEFAULT_PALETTE_RGB`。
- 主界面不要求用户理解或配置 palette。

高级设置：

- 支持选择 palette JSON 文件。
- 显示 palette 的颜色块、颜色名、index 和 RGB 值。
- 提供“恢复默认 palette”操作。
- palette 文件格式沿用 CLI `--palette` 使用的 JSON 结构。

约束：

- palette index 必须与固件/屏幕支持的 4-bit 颜色索引兼容。
- GUI 需要在加载时校验 JSON 结构和 RGB 值范围。
- 自定义 palette 只影响转换预览和 frame/BMP 生成，不改变固件侧颜色定义。

理由：

- CLI 已支持 `--palette`，GUI 需要覆盖该能力。
- palette 属于高级能力，默认暴露在主流程会增加误操作风险。

### 发送协议

结论：GUI 内部发送 packed frame 字节，保持和当前 CLI / 固件协议一致；BMP 只是保存、预览和复测输入产物，不直接 POST BMP 文件。

普通图片模式：

```text
Pillow Image -> convert_image(...) -> result.frame -> POST /api/v1/display
```

已转换 BMP 直发模式：

```text
800x480 BMP -> 读取像素 -> 映射到 7 色索引 -> pack frame -> POST /api/v1/display
```

协议要求：

- 请求路径：`POST /api/v1/display`。
- 请求体：`epd7in3f-4bpp-packed-v1` frame，当前长度为 `192000` 字节。
- Header 包含宽、高、frame format 和 SHA-256，与 `epaperctl.network.post_display()` 保持一致。

UI 命名：

- 用户界面可以使用“发送图片”“发送到屏幕”等表达。
- 实现层必须明确是发送 frame，不是上传 BMP。

### 已转换 BMP 直发校验

结论：已转换 BMP 直发模式严格要求输入 BMP 尺寸为 `800x480`；尺寸不符时提示用户改走普通图片转换模式。

规则：

- BMP 尺寸为 `800x480`：进入已转换 BMP 直发模式，不执行 resize、contain、cover 或调参。
- BMP 尺寸不是 `800x480`：不允许作为直发成品图发送；提示“尺寸不匹配，是否按普通图片重新转换？”。
- 非 BMP 普通图片始终走普通图片转换模式。

理由：

- 直发模式的核心价值是保留调优候选图的精确结果。
- 一旦对 BMP 做 resize 或 fit，就不再是直发模式，容易误判候选效果。

### 取消与停止等待

结论：首版不做真正取消刷新，只提供“停止等待/停止轮询”。

原因：

- 当前固件协议没有取消正在执行 job 的接口。
- 墨水屏开始刷新后，中途取消不可靠，也不应在 GUI 中承诺可取消。

GUI 行为：

- 刷新等待期间可点击“停止等待”。
- “停止等待”只停止 GUI 侧状态轮询，不中止 ESP32 正在执行的 refresh task。
- 停止等待后 UI 提示设备可能仍在刷新。
- 用户可手动点击“读取状态”重新同步设备状态。

不支持：

- 取消当前屏幕刷新。
- 中止 ESP32 正在执行的 refresh task。
- 回滚屏幕显示内容。

### GUI 本地偏好

结论：GUI 保存最近使用状态和界面偏好到 `%USERPROFILE%\.epaperctl\gui_config.json`；token 继续沿用现有 `%USERPROFILE%\.epaperctl\config.json`。

保存内容：

- 最近打开图片列表。
- 最近打开候选集目录。
- 默认输出目录。
- 最近一次 `fit`、`dither`、`rotate`。
- 最近一次亮度、对比度、饱和度、gamma。
- 高级调优 brightness/contrast/saturation/gamma 参数列表。
- 窗口大小和布局状态。
- 最近选择的设备标识或手动 IP。

分离策略：

- `config.json`：保存 CLI/GUI 共用的默认设备和 token。
- `gui_config.json`：保存 GUI 专用偏好，不保存 token 明文。

理由：

- GUI 需要恢复最近工作上下文，减少重复选择图片和参数。
- token 属于敏感配置，继续沿用已有配置路径和访问逻辑，避免多份敏感数据。

### 首版验收标准

结论：首版 GUI 必须通过端到端验收，不只验证窗口能打开。

验收清单：

1. 启动 GUI 后自动发现 `esp32s3-epaper-dc1dcc`，并显示设备 IP、端口、busy 状态。
2. 打开普通 `JPG/PNG/WebP` 图片，生成原图预览和 7 色转换预览。
3. 修改 `dither`、亮度、对比度、饱和度、gamma 等参数后，预览自动防抖刷新。
4. 点击“发送到屏幕”后，设备执行刷新；GUI 显示 job_id、进度、最终 `done` 状态。
5. 打开 `800x480` BMP 时进入已转换 BMP 直发模式，不二次调参。
6. 打开包含 `selected.csv` 的候选集目录后，能从列表中选择任意候选图直接上屏。
7. token 错误时显示 `auth_failed` 或等价中文错误提示，不打印 token 原文。
8. 设备 busy 时禁用新的设备写操作，但仍允许本地预览和读取 status。
9. Windows `onefile` exe 在未安装项目源码的环境中可启动，并能完成发现设备、预览转换和发送刷新。

## 首版实现计划草案

1. 调整 Python 包依赖：加入 PySide6，确认 Pillow 和现有 `epaperctl` 模块可被 GUI 直接复用。
2. 新增 `epaperctl.gui` 包和最小窗口入口。
3. 实现数据模型：设备、转换参数、候选项、任务状态、GUI 偏好。
4. 实现后台 worker：设备发现、状态读取、图片转换、发送刷新、清屏、测试图案。
5. 实现主窗口：图片预览、参数面板、设备面板、状态/日志区。
6. 实现已转换 BMP 直发模式和候选集模式。
7. 实现高级调优入口：profile + brightness/contrast/saturation/gamma 列表。
8. 实现配置读写：token/default device 复用 `config.json`，GUI 偏好写 `gui_config.json`。
9. 实现 PyInstaller `onefile` 打包脚本。
10. 按首版验收标准执行测试，并把结果写入 `docs/test_report.md`。

## 实现状态

当前已开始实现首版 GUI：

- 新增 `epaperctl.gui` 子包。
- 新增 `tools\run_gui.py` 源码运行入口。
- 新增 `tools\build_gui_onefile.ps1` Windows onefile 打包脚本。
- `cli\pyproject.toml` 新增 `gui` optional dependencies：`PySide6` 和 `pyinstaller`。
- GUI 服务层已支持：
  - 普通图片转换并保存 `converted.bmp`、`preview.png`、`metadata.json`。
  - `800x480` BMP 严格直发校验与 frame 打包。
  - 设备发现、状态、发送、清屏、测试图案。
  - 候选集 `selected.csv` 读取。
  - GUI 本地偏好读写。
  - 调优参数列表解析和候选数量估算。
- PySide6 主窗口已覆盖：
  - 单张图片模式。
  - 已转换 BMP 直发模式。
  - 设备发现/手动 IP/status/default device。
  - token 输入/隐藏/保存。
  - 参数自动防抖预览。
  - 候选集选择、发送当前、下一张并发送。
  - 清屏和测试图案。

## 待确认问题

后续按问题逐项确认，并将结论写回本文。
