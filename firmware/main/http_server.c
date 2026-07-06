#include "http_server.h"

#include <stdio.h>
#include <string.h>
#include <strings.h>

#include "auth_config.h"
#include "board_config.h"
#include "device_identity.h"
#include "esp_check.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "frame_store.h"
#include "mbedtls/sha256.h"
#include "refresh_task.h"
#include "status.h"

#define HTTP_PORT 47374
static const char *TAG = "http_server";

static esp_err_t send_json(httpd_req_t *req, int status, const char *json) {
    char status_line[32];
    if (status == 200) {
        snprintf(status_line, sizeof(status_line), "200 OK");
    } else if (status == 202) {
        snprintf(status_line, sizeof(status_line), "202 Accepted");
    } else if (status == 400) {
        snprintf(status_line, sizeof(status_line), "400 Bad Request");
    } else if (status == 401) {
        snprintf(status_line, sizeof(status_line), "401 Unauthorized");
    } else if (status == 409) {
        snprintf(status_line, sizeof(status_line), "409 Conflict");
    } else {
        snprintf(status_line, sizeof(status_line), "500 Internal Server Error");
    }
    httpd_resp_set_status(req, status_line);
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_sendstr(req, json);
}

static esp_err_t send_error(httpd_req_t *req, int status, const char *code, const char *message) {
    char json[256];
    epaper_status_t snapshot;
    epaper_status_snapshot(&snapshot);
    snprintf(json, sizeof(json),
             "{\"state\":\"error\",\"job_id\":\"%s\",\"error_code\":\"%s\",\"error_message\":\"%s\"}",
             snapshot.job_id, code, message);
    return send_json(req, status, json);
}

static bool check_auth(httpd_req_t *req) {
    char token[96] = {0};
    if (httpd_req_get_hdr_value_str(req, "X-Epaper-Token", token, sizeof(token)) != ESP_OK) {
        return false;
    }
    return auth_config_token_matches(token);
}

static esp_err_t status_handler(httpd_req_t *req) {
    epaper_status_t st;
    epaper_status_snapshot(&st);
    char json[384];
    if (st.error_code[0]) {
        snprintf(json, sizeof(json),
                 "{\"state\":\"%s\",\"job_id\":\"%s\",\"progress\":%d,\"error_code\":\"%s\",\"error_message\":\"%s\"}",
                 epaper_status_state_name(st.state), st.job_id, st.progress, st.error_code, st.error_message);
    } else {
        snprintf(json, sizeof(json),
                 "{\"state\":\"%s\",\"job_id\":\"%s\",\"progress\":%d,\"error_code\":null,\"error_message\":null}",
                 epaper_status_state_name(st.state), st.job_id, st.progress);
    }
    return send_json(req, 200, json);
}

static esp_err_t info_handler(httpd_req_t *req) {
    char json[384];
    snprintf(json, sizeof(json),
             "{\"type\":\"epaper-server\",\"version\":1,\"device_id\":\"%s\",\"device_name\":\"%s\","
             "\"device\":\"%s\",\"board_id\":\"%s\",\"display\":\"%s\",\"width\":%d,\"height\":%d,"
             "\"colors\":%d,\"frame_format\":\"%s\",\"http\":%d,\"busy\":%s}",
             device_identity_id(), device_identity_name(), EPAPER_DEVICE_KIND, EPAPER_BOARD_ID,
             EPAPER_DISPLAY_ID, EPAPER_DISPLAY_WIDTH, EPAPER_DISPLAY_HEIGHT, EPAPER_DISPLAY_COLORS,
             EPAPER_FRAME_FORMAT, HTTP_PORT, epaper_status_is_busy() ? "true" : "false");
    return send_json(req, 200, json);
}

static esp_err_t validate_frame_headers(httpd_req_t *req, char *sha_hex, size_t sha_hex_size) {
    char value[80] = {0};
    if (req->content_len != EPAPER_FRAME_BYTES) {
        return ESP_ERR_INVALID_SIZE;
    }
    char expected[16];
    snprintf(expected, sizeof(expected), "%d", EPAPER_DISPLAY_WIDTH);
    if (httpd_req_get_hdr_value_str(req, "X-Epaper-Width", value, sizeof(value)) != ESP_OK || strcmp(value, expected) != 0) {
        return ESP_ERR_INVALID_ARG;
    }
    snprintf(expected, sizeof(expected), "%d", EPAPER_DISPLAY_HEIGHT);
    if (httpd_req_get_hdr_value_str(req, "X-Epaper-Height", value, sizeof(value)) != ESP_OK || strcmp(value, expected) != 0) {
        return ESP_ERR_INVALID_ARG;
    }
    if (httpd_req_get_hdr_value_str(req, "X-Epaper-Format", value, sizeof(value)) != ESP_OK || strcmp(value, EPAPER_FRAME_FORMAT) != 0) {
        return ESP_ERR_INVALID_ARG;
    }
    if (httpd_req_get_hdr_value_str(req, "X-Epaper-Sha256", sha_hex, sha_hex_size) != ESP_OK || strlen(sha_hex) != 64) {
        return ESP_ERR_INVALID_ARG;
    }
    return ESP_OK;
}

static void hex_encode(const uint8_t digest[32], char out[65]) {
    static const char *hex = "0123456789abcdef";
    for (int i = 0; i < 32; ++i) {
        out[i * 2] = hex[digest[i] >> 4];
        out[i * 2 + 1] = hex[digest[i] & 0x0f];
    }
    out[64] = '\0';
}

static esp_err_t receive_frame_to_spiffs(httpd_req_t *req, const char *expected_sha) {
    FILE *file = NULL;
    if (frame_store_open_write(&file) != ESP_OK) {
        return ESP_FAIL;
    }
    mbedtls_sha256_context sha;
    mbedtls_sha256_init(&sha);
    mbedtls_sha256_starts(&sha, 0);
    char buf[2048];
    int remaining = req->content_len;
    int received = 0;
    while (remaining > 0) {
        int chunk = httpd_req_recv(req, buf, remaining < (int)sizeof(buf) ? remaining : (int)sizeof(buf));
        if (chunk <= 0) {
            fclose(file);
            mbedtls_sha256_free(&sha);
            return ESP_FAIL;
        }
        if (fwrite(buf, 1, chunk, file) != (size_t)chunk) {
            fclose(file);
            mbedtls_sha256_free(&sha);
            return ESP_ERR_INVALID_RESPONSE;
        }
        mbedtls_sha256_update(&sha, (const unsigned char *)buf, chunk);
        remaining -= chunk;
        received += chunk;
        epaper_status_set_state(EPAPER_STATE_UPLOADING, received * 100 / EPAPER_FRAME_BYTES);
    }
    fclose(file);
    uint8_t digest[32];
    char actual[65];
    mbedtls_sha256_finish(&sha, digest);
    mbedtls_sha256_free(&sha);
    hex_encode(digest, actual);
    if (strcasecmp(actual, expected_sha) != 0) {
        ESP_LOGE(TAG, "sha mismatch expected=%s actual=%s", expected_sha, actual);
        return ESP_ERR_INVALID_CRC;
    }
    return ESP_OK;
}

static esp_err_t display_handler(httpd_req_t *req) {
    if (!check_auth(req)) {
        return send_error(req, 401, "auth_failed", "token missing or invalid");
    }
    if (epaper_status_is_busy()) {
        return send_error(req, 409, "busy", "device is busy");
    }
    char sha_hex[65] = {0};
    esp_err_t err = validate_frame_headers(req, sha_hex, sizeof(sha_hex));
    if (err == ESP_ERR_INVALID_SIZE) {
        return send_error(req, 400, "invalid_size", "frame size does not match board display");
    }
    if (err != ESP_OK) {
        return send_error(req, 400, "invalid_format", "invalid frame headers");
    }
    char job_id[32];
    epaper_status_begin_job(EPAPER_STATE_UPLOADING, job_id, sizeof(job_id));
    err = receive_frame_to_spiffs(req, sha_hex);
    if (err == ESP_ERR_INVALID_CRC) {
        epaper_status_set_error("hash_mismatch", "sha256 mismatch");
        return send_error(req, 400, "hash_mismatch", "sha256 mismatch");
    }
    if (err != ESP_OK) {
        epaper_status_set_error("spiffs_write_failed", "failed to store frame");
        return send_error(req, 500, "spiffs_write_failed", "failed to store frame");
    }
    epaper_status_set_state(EPAPER_STATE_QUEUED, 100);
    if (refresh_task_enqueue(REFRESH_COMMAND_FRAME) != ESP_OK) {
        epaper_status_set_error("internal_error", "failed to queue refresh");
        return send_error(req, 500, "internal_error", "failed to queue refresh");
    }
    char json[96];
    snprintf(json, sizeof(json), "{\"job_id\":\"%s\",\"state\":\"queued\"}", job_id);
    return send_json(req, 202, json);
}

static esp_err_t frame_handler(httpd_req_t *req) {
    if (!check_auth(req)) {
        return send_error(req, 401, "auth_failed", "token missing or invalid");
    }
    if (epaper_status_is_busy()) {
        return send_error(req, 409, "busy", "device is busy");
    }
    char sha_hex[65] = {0};
    esp_err_t err = validate_frame_headers(req, sha_hex, sizeof(sha_hex));
    if (err != ESP_OK) {
        return send_error(req, err == ESP_ERR_INVALID_SIZE ? 400 : 400, err == ESP_ERR_INVALID_SIZE ? "invalid_size" : "invalid_format", "invalid frame upload");
    }
    char job_id[32];
    epaper_status_begin_job(EPAPER_STATE_UPLOADING, job_id, sizeof(job_id));
    err = receive_frame_to_spiffs(req, sha_hex);
    if (err != ESP_OK) {
        epaper_status_set_error(err == ESP_ERR_INVALID_CRC ? "hash_mismatch" : "spiffs_write_failed", "frame upload failed");
        return send_error(req, err == ESP_ERR_INVALID_CRC ? 400 : 500, err == ESP_ERR_INVALID_CRC ? "hash_mismatch" : "spiffs_write_failed", "frame upload failed");
    }
    epaper_status_set_done();
    return send_json(req, 200, "{\"state\":\"done\"}");
}

static esp_err_t refresh_handler(httpd_req_t *req) {
    if (!check_auth(req)) {
        return send_error(req, 401, "auth_failed", "token missing or invalid");
    }
    if (epaper_status_is_busy()) {
        return send_error(req, 409, "busy", "device is busy");
    }
    if (frame_store_has_frame() != ESP_OK) {
        return send_error(req, 400, "invalid_size", "no complete frame saved");
    }
    char job_id[32];
    epaper_status_begin_job(EPAPER_STATE_QUEUED, job_id, sizeof(job_id));
    if (refresh_task_enqueue(REFRESH_COMMAND_FRAME) != ESP_OK) {
        epaper_status_set_error("internal_error", "failed to queue refresh");
        return send_error(req, 500, "internal_error", "failed to queue refresh");
    }
    char json[96];
    snprintf(json, sizeof(json), "{\"job_id\":\"%s\",\"state\":\"queued\"}", job_id);
    return send_json(req, 202, json);
}

static esp_err_t clear_handler(httpd_req_t *req) {
    if (!check_auth(req)) {
        return send_error(req, 401, "auth_failed", "token missing or invalid");
    }
    if (epaper_status_is_busy()) {
        return send_error(req, 409, "busy", "device is busy");
    }
    char body[16] = {0};
    if (req->content_len > 0) {
        httpd_req_recv(req, body, req->content_len < (int)sizeof(body) - 1 ? req->content_len : (int)sizeof(body) - 1);
    }
    refresh_command_type_t type = strstr(body, "black") ? REFRESH_COMMAND_CLEAR_BLACK : REFRESH_COMMAND_CLEAR_WHITE;
    char job_id[32];
    epaper_status_begin_job(EPAPER_STATE_QUEUED, job_id, sizeof(job_id));
    if (refresh_task_enqueue(type) != ESP_OK) {
        epaper_status_set_error("internal_error", "failed to queue clear");
        return send_error(req, 500, "internal_error", "failed to queue clear");
    }
    char json[96];
    snprintf(json, sizeof(json), "{\"job_id\":\"%s\",\"state\":\"queued\"}", job_id);
    return send_json(req, 202, json);
}

static esp_err_t test_pattern_handler(httpd_req_t *req) {
    if (!check_auth(req)) {
        return send_error(req, 401, "auth_failed", "token missing or invalid");
    }
    if (epaper_status_is_busy()) {
        return send_error(req, 409, "busy", "device is busy");
    }
    char job_id[32];
    epaper_status_begin_job(EPAPER_STATE_QUEUED, job_id, sizeof(job_id));
    if (refresh_task_enqueue(REFRESH_COMMAND_TEST_PATTERN) != ESP_OK) {
        epaper_status_set_error("internal_error", "failed to queue test pattern");
        return send_error(req, 500, "internal_error", "failed to queue test pattern");
    }
    char json[96];
    snprintf(json, sizeof(json), "{\"job_id\":\"%s\",\"state\":\"queued\"}", job_id);
    return send_json(req, 202, json);
}

esp_err_t epaper_http_server_start(void) {
    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.server_port = HTTP_PORT;
    config.ctrl_port = 47375;
    config.stack_size = 8192;
    httpd_handle_t server = NULL;
    ESP_RETURN_ON_ERROR(httpd_start(&server, &config), TAG, "httpd_start failed");

    httpd_uri_t status_uri = {.uri = "/api/v1/status", .method = HTTP_GET, .handler = status_handler};
    httpd_uri_t info_uri = {.uri = "/api/v1/info", .method = HTTP_GET, .handler = info_handler};
    httpd_uri_t display_uri = {.uri = "/api/v1/display", .method = HTTP_POST, .handler = display_handler};
    httpd_uri_t frame_uri = {.uri = "/api/v1/frame", .method = HTTP_POST, .handler = frame_handler};
    httpd_uri_t refresh_uri = {.uri = "/api/v1/refresh", .method = HTTP_POST, .handler = refresh_handler};
    httpd_uri_t clear_uri = {.uri = "/api/v1/clear", .method = HTTP_POST, .handler = clear_handler};
    httpd_uri_t test_uri = {.uri = "/api/v1/test-pattern", .method = HTTP_POST, .handler = test_pattern_handler};
    httpd_register_uri_handler(server, &status_uri);
    httpd_register_uri_handler(server, &info_uri);
    httpd_register_uri_handler(server, &display_uri);
    httpd_register_uri_handler(server, &frame_uri);
    httpd_register_uri_handler(server, &refresh_uri);
    httpd_register_uri_handler(server, &clear_uri);
    httpd_register_uri_handler(server, &test_uri);
    ESP_LOGI(TAG, "HTTP server listening on %d", HTTP_PORT);
    return ESP_OK;
}
