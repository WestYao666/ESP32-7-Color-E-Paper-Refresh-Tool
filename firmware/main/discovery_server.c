#include "discovery_server.h"

#include <errno.h>
#include <string.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <unistd.h>

#include "board_config.h"
#include "device_identity.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "status.h"

#define DISCOVERY_PORT 47373
#define HTTP_PORT 47374

static const char *TAG = "discovery";

static void discovery_task(void *arg) {
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) {
        ESP_LOGE(TAG, "socket failed errno=%d", errno);
        vTaskDelete(NULL);
        return;
    }
    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_port = htons(DISCOVERY_PORT),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    if (bind(sock, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        ESP_LOGE(TAG, "bind failed errno=%d", errno);
        close(sock);
        vTaskDelete(NULL);
        return;
    }
    ESP_LOGI(TAG, "UDP discovery listening on %d", DISCOVERY_PORT);
    while (true) {
        char rx[64] = {0};
        struct sockaddr_in source = {0};
        socklen_t source_len = sizeof(source);
        int len = recvfrom(sock, rx, sizeof(rx) - 1, 0, (struct sockaddr *)&source, &source_len);
        if (len <= 0) {
            continue;
        }
        if (strcmp(rx, "EPAPER_DISCOVER_V1") != 0) {
            continue;
        }
        char response[384];
        snprintf(response, sizeof(response),
                 "{\"type\":\"epaper-server\",\"version\":1,\"device_id\":\"%s\",\"device_name\":\"%s\","
                 "\"device\":\"%s\",\"board_id\":\"%s\",\"display\":\"%s\",\"width\":%d,\"height\":%d,"
                 "\"colors\":%d,\"frame_format\":\"%s\",\"http\":%d,\"busy\":%s}",
                 device_identity_id(), device_identity_name(), EPAPER_DEVICE_KIND, EPAPER_BOARD_ID,
                 EPAPER_DISPLAY_ID, EPAPER_DISPLAY_WIDTH, EPAPER_DISPLAY_HEIGHT, EPAPER_DISPLAY_COLORS,
                 EPAPER_FRAME_FORMAT, HTTP_PORT, epaper_status_is_busy() ? "true" : "false");
        sendto(sock, response, strlen(response), 0, (struct sockaddr *)&source, source_len);
    }
}

esp_err_t discovery_server_start(void) {
    BaseType_t ok = xTaskCreate(discovery_task, "epaper_discovery", 4096, NULL, 5, NULL);
    return ok == pdPASS ? ESP_OK : ESP_FAIL;
}
