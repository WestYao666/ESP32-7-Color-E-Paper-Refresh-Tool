#pragma once

#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "board_config.h"
#warning "firmware/main/secrets.h not found; using placeholder Wi-Fi and token values"
#define EPAPER_WIFI_SSID "your-ssid"
#define EPAPER_WIFI_PASSWORD "your-password"
#define EPAPER_AUTH_TOKEN "change-me"
#define EPAPER_DEVICE_NAME EPAPER_DEFAULT_DEVICE_NAME
#endif
