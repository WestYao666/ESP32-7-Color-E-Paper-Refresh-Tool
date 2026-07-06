#pragma once

#include <stdio.h>

#include "board_config.h"
#include "esp_err.h"

esp_err_t frame_store_mount(void);
esp_err_t frame_store_open_write(FILE **out);
esp_err_t frame_store_open_read(FILE **out);
esp_err_t frame_store_has_frame(void);
