# ESP32-S3 E-Paper Refresh Protocol

本文是 Windows CLI 与 ESP32-S3 固件之间的协议契约。

## 常量

| 名称 | 值 |
| --- | --- |
| Display | Waveshare 7.3inch e-Paper HAT (F) |
| Width | `800` |
| Height | `480` |
| Colors | `7` |
| UDP discovery port | `47373` |
| HTTP port | `47374` |
| Frame format | `epd7in3f-4bpp-packed-v1` |
| Frame bytes | `192000` |

## 颜色索引

| Index | Color |
| --- | --- |
| `0x0` | black |
| `0x1` | white |
| `0x2` | green |
| `0x3` | blue |
| `0x4` | red |
| `0x5` | yellow |
| `0x6` | orange |
| `0x7` | clean/unavailable，不用于正常图片 |

## Packed Frame

Frame 为完整横屏 `800x480` 图像。

- 每像素 4 bit。
- 横向相邻两个像素打包为 1 字节。
- 高 4 bit 为左侧像素颜色索引，低 4 bit 为右侧像素颜色索引。
- 字节顺序为从上到下、每行从左到右。
- 总长度必须为 `800 * 480 / 2 = 192000` 字节。

```text
byte = (left_color << 4) | right_color
offset = y * (800 / 2) + (x / 2)
```

## UDP Discovery

CLI 向 UDP `47373` 广播：

```text
EPAPER_DISCOVER_V1
```

设备回复 JSON：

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

发现接口不鉴权，不暴露 token，不执行任何刷屏动作。

## HTTP Discovery Fallback

Windows 多网卡、防火墙或路由器设置可能导致 UDP broadcast 丢包。CLI 在 UDP discovery 没有结果时，可以对本机 ARP 表中的局域网候选 IP 调用只读 HTTP fallback：

### `GET /api/v1/info`

只读接口，不需要 token，不执行任何刷屏动作。

响应字段与 UDP discovery 响应保持一致：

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

## Authentication

HTTP 写接口必须带 shared token：

```text
X-Epaper-Token: <token>
```

只读接口和 UDP 发现首版不鉴权。

CLI token 读取优先级：

1. 命令行参数 `--token`
2. 环境变量 `EPAPER_AUTH_TOKEN`
3. 本地配置文件 `%USERPROFILE%\.epaperctl\config.json`

## HTTP API

### `GET /api/v1/status`

只读接口，不需要 token。

响应：

```json
{
  "state": "idle",
  "job_id": "20260704-153012-001",
  "progress": 0,
  "error_code": null,
  "error_message": null
}
```

当前固件实现只返回上述任务字段；Wi-Fi IP、存储空间等诊断字段后续可以扩展，客户端不得依赖它们必然存在。

`state` 取值：

```text
idle
uploading
queued
refreshing
done
error
```

`progress` 首版只在上传阶段精确；刷新阶段只依赖 `state=refreshing`。

### `POST /api/v1/display`

上传完整 packed frame 并异步刷新。

请求头：

```text
Content-Type: application/octet-stream
X-Epaper-Width: 800
X-Epaper-Height: 480
X-Epaper-Format: epd7in3f-4bpp-packed-v1
X-Epaper-Sha256: <hex>
X-Epaper-Token: <token>
```

请求体：`192000` 字节 packed frame。

成功响应：

```http
202 Accepted
```

```json
{
  "job_id": "20260704-153012-001",
  "state": "queued"
}
```

忙碌时返回 `409 busy`，不排队、不覆盖。

### `POST /api/v1/frame`

上传 packed frame，仅保存为最近 frame，不触发刷新。写接口，需要 token。

### `POST /api/v1/refresh`

刷新最近上传的 frame。写接口，需要 token。

### `POST /api/v1/clear`

维护接口，清屏。写接口，需要 token。

请求体使用纯文本指定颜色；空请求体默认为白色：

```text
white
black
```

### `POST /api/v1/test-pattern`

维护接口，由固件生成测试图案并刷新。写接口，需要 token。

测试图案包含：

- 7 色横向色块
- 黑色边框
- 四角方向标记
- 中心短设备标识

## Error Codes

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

错误响应：

```json
{
  "state": "error",
  "job_id": "20260704-153012-001",
  "error_code": "hash_mismatch",
  "error_message": "sha256 mismatch"
}
```
