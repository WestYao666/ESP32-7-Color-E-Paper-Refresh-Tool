#pragma once

#include <stdint.h>

#include "board_config.h"
#include "esp_err.h"

#define EPAPER_7IN3F_WIDTH EPAPER_DISPLAY_WIDTH
#define EPAPER_7IN3F_HEIGHT EPAPER_DISPLAY_HEIGHT
#define EPAPER_7IN3F_FRAME_BYTES EPAPER_FRAME_BYTES

#define EPAPER_7IN3F_BLACK 0x0
#define EPAPER_7IN3F_WHITE 0x1
#define EPAPER_7IN3F_GREEN 0x2
#define EPAPER_7IN3F_BLUE 0x3
#define EPAPER_7IN3F_RED 0x4
#define EPAPER_7IN3F_YELLOW 0x5
#define EPAPER_7IN3F_ORANGE 0x6
#define EPAPER_7IN3F_CLEAN 0x7

esp_err_t epaper_7in3f_bus_init(void);
esp_err_t epaper_7in3f_display_file(const char *path);
esp_err_t epaper_7in3f_clear(uint8_t color);
esp_err_t epaper_7in3f_test_pattern(const char *label);
