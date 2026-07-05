#include "discovery_server.h"
#include "device_identity.h"
#include "epaper_7in3f.h"
#include "esp_log.h"
#include "frame_store.h"
#include "http_server.h"
#include "nvs_flash.h"
#include "refresh_task.h"
#include "status.h"
#include "wifi_config.h"

static const char *TAG = "app_main";

void app_main(void) {
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    epaper_status_init();
    ESP_ERROR_CHECK(device_identity_init());
    ESP_LOGI(TAG, "device_id=%s device_name=%s", device_identity_id(), device_identity_name());

    ESP_ERROR_CHECK(frame_store_mount());
    ESP_ERROR_CHECK(epaper_7in3f_bus_init());
    ESP_ERROR_CHECK(refresh_task_start());
    ESP_ERROR_CHECK(wifi_config_start());
    ESP_ERROR_CHECK(discovery_server_start());
    ESP_ERROR_CHECK(epaper_http_server_start());
    ESP_LOGI(TAG, "ESP32-S3 e-paper server started");
}
