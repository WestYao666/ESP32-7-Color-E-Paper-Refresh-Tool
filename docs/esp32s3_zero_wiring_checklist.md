# ESP32-S3-Zero Wiring Checklist

This checklist is the current hardware authority for Waveshare ESP32-S3-Zero + Waveshare 7.3inch e-Paper HAT (F).

## Wiring

| e-Paper HAT pin | ESP32-S3-Zero pin |
| --- | --- |
| `VCC` | `3V3` |
| `GND` | `GND` |
| `DIN` | `GPIO4` |
| `CLK` | `GPIO5` |
| `CS` | `GPIO6` |
| `DC` | `GPIO9` |
| `RST` | `GPIO10` |
| `BUSY` | `GPIO1` |

## Avoid

- Do not connect the panel to `GPIO0`; it is BOOT.
- Do not use `GPIO21`; it drives the onboard WS2812 RGB LED.
- Do not use `GPIO43/GPIO44`; keep UART0 free.
- Do not use `GPIO19/GPIO20`; they are USB/JTAG-related on ESP32-S3.
- Do not use `GPIO26~GPIO37`; they are flash/PSRAM-related on this class of module.
- Do not use `GPIO3/GPIO45/GPIO46`; they are strapping-sensitive.
- Do not use `GPIO14/GPIO15/GPIO16/GPIO17/GPIO18/GPIO38/GPIO39/GPIO40/GPIO41/GPIO42/GPIO45`; these are excluded by the current field wiring constraint.
- Do not use `GPIO7/GPIO8`; field testing showed repeated reboot loops when the panel was connected there.
- Do not connect HAT `VCC` to `5V`; keep the HAT and control signals at `3V3`.
- Do not connect `MISO`; the panel uses 4-line SPI write path and this firmware does not use MISO.

## Before Power-On

- Confirm the ESP32-S3-Zero USB cable is connected to the PC and enumerates as `COM3`.
- Confirm HAT `VCC=3V3` and `GND=GND`.
- Confirm the HAT switch, FPC cable orientation, and FPC lock are seated.
- Confirm no old ESP32-C3 wiring remains on the panel pins.

## Firmware State

The current firmware expects:

```text
MOSI=GPIO4
SCK=GPIO5
CS=GPIO6
DC=GPIO9
RST=GPIO10
BUSY=GPIO1
```

The expected serial line is:

```text
SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 clock=500000
```

The current network target is:

```text
device_id=esp32s3-epaper-dc1dcc
host=192.168.31.243
http=47374
```

## Acceptance Command

After wiring, run from the repository root:

```powershell
.\tools\diagnose_epaper_refresh.ps1 -DurationSeconds 240
```

The script defaults to `COM3` and `192.168.31.243`.

## Pass Criteria

- HTTP status reaches `done`.
- Serial log contains `SPI ready MOSI=4 SCK=5 CS=6 DC=9 RST=10 BUSY=1 clock=500000`.
- Serial log contains `display refresh sequence start`.
- Serial log contains `display refresh sequence done`.
- BUSY shows refresh activity, preferably `BUSY became active stage=display-refresh`.
- Script `Acceptance summary` reports the protocol/log path passed.
- The panel visibly flashes/refreshed and displays the test pattern.

## Fail Criteria

- `BUSY did not become active stage=display-refresh`.
- HTTP status reaches `error`.
- Script reports `hardware refresh failed`.
- No visible panel refresh occurs even if HTTP status is `done`.

If any fail criterion appears, recheck `BUSY=GPIO1`, `CS=GPIO6`, `CLK=GPIO5`, `DIN=GPIO4`, `DC=GPIO9`, `RST=GPIO10`, `VCC=3V3`, HAT switch, and the FPC cable.
