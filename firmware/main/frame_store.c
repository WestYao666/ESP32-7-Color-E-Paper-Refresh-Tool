#include "frame_store.h"

#include <sys/stat.h>

#include "esp_log.h"
#include "esp_spiffs.h"

static const char *TAG = "frame_store";

esp_err_t frame_store_mount(void) {
    esp_vfs_spiffs_conf_t conf = {
        .base_path = "/spiffs",
        .partition_label = NULL,
        .max_files = 4,
        .format_if_mount_failed = true,
    };
    esp_err_t err = esp_vfs_spiffs_register(&conf);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "SPIFFS mount failed: %s", esp_err_to_name(err));
        return err;
    }
    size_t total = 0;
    size_t used = 0;
    ESP_ERROR_CHECK_WITHOUT_ABORT(esp_spiffs_info(NULL, &total, &used));
    ESP_LOGI(TAG, "SPIFFS mounted total=%u used=%u", (unsigned)total, (unsigned)used);
    return ESP_OK;
}

esp_err_t frame_store_open_write(FILE **out) {
    *out = fopen(EPAPER_FRAME_PATH, "wb");
    return *out ? ESP_OK : ESP_FAIL;
}

esp_err_t frame_store_open_read(FILE **out) {
    *out = fopen(EPAPER_FRAME_PATH, "rb");
    return *out ? ESP_OK : ESP_FAIL;
}

esp_err_t frame_store_has_frame(void) {
    struct stat st;
    if (stat(EPAPER_FRAME_PATH, &st) != 0) {
        return ESP_ERR_NOT_FOUND;
    }
    return st.st_size == EPAPER_FRAME_BYTES ? ESP_OK : ESP_ERR_INVALID_SIZE;
}

