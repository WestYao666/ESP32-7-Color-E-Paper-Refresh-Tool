#pragma once

#include "esp_err.h"

typedef enum {
    REFRESH_COMMAND_FRAME = 0,
    REFRESH_COMMAND_CLEAR_WHITE,
    REFRESH_COMMAND_CLEAR_BLACK,
    REFRESH_COMMAND_TEST_PATTERN,
} refresh_command_type_t;

esp_err_t refresh_task_start(void);
esp_err_t refresh_task_enqueue(refresh_command_type_t type);

