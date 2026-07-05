#include "device_identity.h"

#include <stdio.h>

#include "esp_mac.h"
#include "secrets_defaults.h"

static char s_device_id[32];

esp_err_t device_identity_init(void) {
    uint8_t mac[6] = {0};
    esp_err_t err = esp_read_mac(mac, ESP_MAC_WIFI_STA);
    if (err != ESP_OK) {
        return err;
    }
    snprintf(s_device_id, sizeof(s_device_id), "esp32s3-epaper-%02x%02x%02x", mac[3], mac[4], mac[5]);
    return ESP_OK;
}

const char *device_identity_id(void) {
    return s_device_id;
}

const char *device_identity_name(void) {
    return EPAPER_DEVICE_NAME;
}
