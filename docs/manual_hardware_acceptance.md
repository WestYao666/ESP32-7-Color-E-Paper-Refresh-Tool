# 手动硬件验收记录

## 2026-07-06 waveshare_esp32_s3_zero

- Board manifest: `firmware/boards/waveshare_esp32_s3_zero_epaper_7in3f.json`
- Board ID: `waveshare_esp32_s3_zero`
- Target: `esp32s3`
- Device: `esp32s3-epaper-dc1dcc`
- Host: `192.168.31.243`
- Serial port: `COM3`
- Display: `waveshare_7in3f`
- Frame format: `epd7in3f-4bpp-packed-v1`
- Wiring: `DIN=GPIO4`, `CLK=GPIO5`, `CS=GPIO6`, `DC=GPIO9`, `RST=GPIO10`, `BUSY=GPIO1`, `VCC=3V3`

Commands run:

```powershell
. F:\esp-idf-v5.5.4\export.ps1
.\tools\build_firmware.ps1 -Board waveshare_esp32_s3_zero -Flash -Port COM3
Invoke-RestMethod -Uri http://192.168.31.243:47374/api/v1/info -TimeoutSec 5
.\tools\diagnose_epaper_refresh.ps1 -Port COM3 -Host 192.168.31.243 -Board waveshare_esp32_s3_zero -DurationSeconds 240
```

Observed `/api/v1/info` fields:

```json
{
  "type": "epaper-server",
  "version": 1,
  "device_id": "esp32s3-epaper-dc1dcc",
  "device_name": "esp32s3-epaper",
  "device": "esp32s3-epaper",
  "board_id": "waveshare_esp32_s3_zero",
  "display": "waveshare_7in3f",
  "width": 800,
  "height": 480,
  "colors": 7,
  "frame_format": "epd7in3f-4bpp-packed-v1",
  "http": 47374,
  "busy": false
}
```

Acceptance result:

- Build: passed.
- Flash: passed.
- Discover: passed.
- Status before test: `idle`.
- Test-pattern request: queued as `job_id=53406-001`.
- Final status: `done`, `progress=100`, no error.
- Serial log: `C:\Users\WEST\AppData\Local\Temp\epaper-refresh-20260706-224716.log`
- Refresh sequence: started and done.
- BUSY activity: observed.
- BUSY no-activity failure: not observed.

Note:

- The diagnostic script did not match `diagnostics.expected_spi_log` during this run because serial capture started after boot and missed the initial `SPI ready ...` line. The refresh path itself passed and the final HTTP state was `done`.
- ESP-IDF emitted Git `safe.directory` warnings for `F:/esp-idf-v5.5.4`, but build and flash completed.
