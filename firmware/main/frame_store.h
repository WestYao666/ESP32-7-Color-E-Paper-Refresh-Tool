#pragma once

#include <stdio.h>

#include "esp_err.h"

#define EPAPER_FRAME_PATH "/spiffs/frame.bin"
#define EPAPER_FRAME_BYTES 192000

esp_err_t frame_store_mount(void);
esp_err_t frame_store_open_write(FILE **out);
esp_err_t frame_store_open_read(FILE **out);
esp_err_t frame_store_has_frame(void);

