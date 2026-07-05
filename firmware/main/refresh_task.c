#include "refresh_task.h"

#include "epaper_7in3f.h"
#include "esp_log.h"
#include "frame_store.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "status.h"
#include "device_identity.h"

static const char *TAG = "refresh_task";
static QueueHandle_t s_queue;

static void finish_from_err(esp_err_t err, const char *code, const char *context) {
    if (err == ESP_OK) {
        epaper_status_set_done();
    } else {
        ESP_LOGE(TAG, "%s failed: %s", context, esp_err_to_name(err));
        epaper_status_set_error(code, context);
    }
}

static void refresh_task_main(void *arg) {
    (void)arg;
    refresh_command_type_t command;
    while (xQueueReceive(s_queue, &command, portMAX_DELAY) == pdTRUE) {
        epaper_status_set_state(EPAPER_STATE_REFRESHING, 0);
        esp_err_t err = ESP_FAIL;
        if (command == REFRESH_COMMAND_FRAME) {
            err = epaper_7in3f_display_file(EPAPER_FRAME_PATH);
            finish_from_err(err, "epaper_refresh_failed", "display frame");
        } else if (command == REFRESH_COMMAND_CLEAR_WHITE) {
            err = epaper_7in3f_clear(EPAPER_7IN3F_WHITE);
            finish_from_err(err, "epaper_refresh_failed", "clear white");
        } else if (command == REFRESH_COMMAND_CLEAR_BLACK) {
            err = epaper_7in3f_clear(EPAPER_7IN3F_BLACK);
            finish_from_err(err, "epaper_refresh_failed", "clear black");
        } else if (command == REFRESH_COMMAND_TEST_PATTERN) {
            err = epaper_7in3f_test_pattern(device_identity_id());
            finish_from_err(err, "epaper_refresh_failed", "test pattern");
        }
    }
}

esp_err_t refresh_task_start(void) {
    s_queue = xQueueCreate(2, sizeof(refresh_command_type_t));
    if (!s_queue) {
        return ESP_ERR_NO_MEM;
    }
    BaseType_t ok = xTaskCreate(refresh_task_main, "epaper_refresh", 8192, NULL, 4, NULL);
    return ok == pdPASS ? ESP_OK : ESP_FAIL;
}

esp_err_t refresh_task_enqueue(refresh_command_type_t type) {
    if (xQueueSend(s_queue, &type, 0) == pdTRUE) {
        ESP_LOGI(TAG, "queued refresh command=%d", type);
        return ESP_OK;
    }
    ESP_LOGE(TAG, "failed to queue refresh command=%d", type);
    return ESP_FAIL;
}
