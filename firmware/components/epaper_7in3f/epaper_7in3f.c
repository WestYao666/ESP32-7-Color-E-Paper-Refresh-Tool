#include "epaper_7in3f.h"

#include <ctype.h>
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define PIN_MOSI GPIO_NUM_4
#define PIN_SCK GPIO_NUM_5
#define PIN_CS GPIO_NUM_6
#define PIN_DC GPIO_NUM_9
#define PIN_RST GPIO_NUM_10
#define PIN_BUSY GPIO_NUM_1
#define EPAPER_USE_RST 1
#define SPI_CLOCK_HZ 500000
#define SPI_CONTROL_BYTEWISE_DEBUG 1
#define INIT_BUSY_TIMEOUT_MS 30000
#define REFRESH_BUSY_TIMEOUT_MS 180000
#define REFRESH_BUSY_ACTIVE_TIMEOUT_MS 3000

static const char *TAG = "epaper_7in3f";
static spi_device_handle_t s_spi;
static bool s_bus_ready;

static void log_pin_levels(const char *stage) {
    ESP_LOGI(TAG, "%s pin levels: BUSY=%d DC=%d RST=%d", stage,
             gpio_get_level(PIN_BUSY), gpio_get_level(PIN_DC), EPAPER_USE_RST ? gpio_get_level(PIN_RST) : -1);
}

static esp_err_t self_test_output_pin(const char *name, gpio_num_t pin) {
    ESP_LOGI(TAG, "GPIO self-test start name=%s pin=%d", name, pin);
    ESP_RETURN_ON_ERROR(gpio_set_level(pin, 1), TAG, "self-test set high failed");
    vTaskDelay(pdMS_TO_TICKS(2));
    ESP_LOGI(TAG, "GPIO self-test name=%s pin=%d set=1 readback=%d", name, pin, gpio_get_level(pin));
    ESP_RETURN_ON_ERROR(gpio_set_level(pin, 0), TAG, "self-test set low failed");
    vTaskDelay(pdMS_TO_TICKS(2));
    ESP_LOGI(TAG, "GPIO self-test name=%s pin=%d set=0 readback=%d", name, pin, gpio_get_level(pin));
    ESP_RETURN_ON_ERROR(gpio_set_level(pin, 1), TAG, "self-test restore high failed");
    vTaskDelay(pdMS_TO_TICKS(2));
    ESP_LOGI(TAG, "GPIO self-test name=%s pin=%d set=1 readback=%d", name, pin, gpio_get_level(pin));
    return ESP_OK;
}

static esp_err_t send_bytes(const uint8_t *data, size_t len, bool is_data) {
    ESP_RETURN_ON_ERROR(gpio_set_level(PIN_DC, is_data ? 1 : 0), TAG, "dc set failed");
    spi_transaction_t tx = {
        .length = len * 8,
        .tx_buffer = data,
    };
    return spi_device_transmit(s_spi, &tx);
}

static esp_err_t send_bytes_bytewise(const uint8_t *data, size_t len, bool is_data) {
    ESP_RETURN_ON_ERROR(gpio_set_level(PIN_DC, is_data ? 1 : 0), TAG, "dc set failed");
    for (size_t i = 0; i < len; ++i) {
        spi_transaction_t tx = {
            .length = 8,
            .tx_buffer = &data[i],
        };
        ESP_RETURN_ON_ERROR(spi_device_transmit(s_spi, &tx), TAG, "byte-wise spi transmit failed");
    }
    return ESP_OK;
}

static esp_err_t send_control_bytes(const uint8_t *data, size_t len, bool is_data) {
    if (SPI_CONTROL_BYTEWISE_DEBUG) {
        return send_bytes_bytewise(data, len, is_data);
    }
    return send_bytes(data, len, is_data);
}

static esp_err_t send_command(uint8_t command) {
    return send_control_bytes(&command, 1, false);
}

static esp_err_t send_data_byte(uint8_t data) {
    return send_control_bytes(&data, 1, true);
}

static esp_err_t wait_busy_high(const char *stage, uint32_t timeout_ms) {
    uint32_t waited = 0;
    int initial_level = gpio_get_level(PIN_BUSY);
    ESP_LOGI(TAG, "BUSY wait start stage=%s level=%d timeout_ms=%u", stage, initial_level, (unsigned)timeout_ms);
    while (gpio_get_level(PIN_BUSY) == 0) {
        if (waited >= timeout_ms) {
            ESP_LOGE(TAG, "BUSY timeout stage=%s after %u ms", stage, (unsigned)timeout_ms);
            return ESP_ERR_TIMEOUT;
        }
        if (waited > 0 && waited % 5000 == 0) {
            ESP_LOGI(TAG, "BUSY still low stage=%s waited_ms=%u", stage, (unsigned)waited);
        }
        vTaskDelay(pdMS_TO_TICKS(10));
        waited += 10;
    }
    ESP_LOGI(TAG, "BUSY wait done stage=%s initial=%d final=%d waited_ms=%u",
             stage, initial_level, gpio_get_level(PIN_BUSY), (unsigned)waited);
    return ESP_OK;
}

static esp_err_t wait_busy_active_then_high(const char *stage, uint32_t active_timeout_ms, uint32_t high_timeout_ms) {
    uint32_t waited_active = 0;
    int initial_level = gpio_get_level(PIN_BUSY);
    ESP_LOGI(TAG, "BUSY activity wait start stage=%s level=%d active_timeout_ms=%u high_timeout_ms=%u",
             stage, initial_level, (unsigned)active_timeout_ms, (unsigned)high_timeout_ms);

    while (gpio_get_level(PIN_BUSY) != 0) {
        if (waited_active >= active_timeout_ms) {
            ESP_LOGE(TAG, "BUSY did not become active stage=%s initial=%d waited_ms=%u",
                     stage, initial_level, (unsigned)waited_active);
            return ESP_ERR_INVALID_STATE;
        }
        vTaskDelay(pdMS_TO_TICKS(10));
        waited_active += 10;
    }

    ESP_LOGI(TAG, "BUSY became active stage=%s waited_ms=%u", stage, (unsigned)waited_active);
    return wait_busy_high(stage, high_timeout_ms);
}

static esp_err_t reset_panel(void) {
    if (!EPAPER_USE_RST) {
        ESP_LOGW(TAG, "panel reset skipped: RST not connected");
        log_pin_levels("reset skipped");
        return ESP_OK;
    }
    log_pin_levels("before reset");
    ESP_RETURN_ON_ERROR(gpio_set_level(PIN_RST, 1), TAG, "rst high failed");
    vTaskDelay(pdMS_TO_TICKS(20));
    log_pin_levels("reset high");
    ESP_RETURN_ON_ERROR(gpio_set_level(PIN_RST, 0), TAG, "rst low failed");
    vTaskDelay(pdMS_TO_TICKS(1));
    log_pin_levels("reset low");
    ESP_RETURN_ON_ERROR(gpio_set_level(PIN_RST, 1), TAG, "rst high failed");
    vTaskDelay(pdMS_TO_TICKS(20));
    log_pin_levels("after reset");
    return ESP_OK;
}

static esp_err_t init_panel(void) {
    ESP_LOGI(TAG, "panel init start");
    ESP_RETURN_ON_ERROR(reset_panel(), TAG, "reset failed");
    vTaskDelay(pdMS_TO_TICKS(20));
    ESP_RETURN_ON_ERROR(wait_busy_high("after-reset", INIT_BUSY_TIMEOUT_MS), TAG, "initial busy wait failed");

    const uint8_t sequence[][8] = {
        {0xAA, 6, 0x49, 0x55, 0x20, 0x08, 0x09, 0x18},
        {0x01, 6, 0x3F, 0x00, 0x32, 0x2A, 0x0E, 0x2A},
        {0x00, 2, 0x5F, 0x69},
        {0x03, 4, 0x00, 0x54, 0x00, 0x44},
        {0x05, 4, 0x40, 0x1F, 0x1F, 0x2C},
        {0x06, 4, 0x6F, 0x1F, 0x1F, 0x22},
        {0x08, 4, 0x6F, 0x1F, 0x1F, 0x22},
        {0x13, 2, 0x00, 0x04},
        {0x30, 1, 0x3C},
        {0x41, 1, 0x00},
        {0x50, 1, 0x3F},
        {0x60, 2, 0x02, 0x00},
        {0x61, 4, 0x03, 0x20, 0x01, 0xE0},
        {0x82, 1, 0x1E},
        {0x84, 1, 0x00},
        {0x86, 1, 0x00},
        {0xE3, 1, 0x2F},
        {0xE0, 1, 0x00},
        {0xE6, 1, 0x00},
    };
    for (size_t i = 0; i < sizeof(sequence) / sizeof(sequence[0]); ++i) {
        ESP_RETURN_ON_ERROR(send_command(sequence[i][0]), TAG, "send command failed");
        ESP_RETURN_ON_ERROR(send_control_bytes(&sequence[i][2], sequence[i][1], true), TAG, "send init data failed");
    }
    ESP_LOGI(TAG, "panel init commands sent");
    return ESP_OK;
}

static esp_err_t turn_on_display(void) {
    ESP_LOGI(TAG, "display refresh sequence start");
    ESP_RETURN_ON_ERROR(send_command(0x04), TAG, "power on failed");
    ESP_RETURN_ON_ERROR(wait_busy_high("power-on", INIT_BUSY_TIMEOUT_MS), TAG, "power on busy timeout");
    ESP_RETURN_ON_ERROR(send_command(0x12), TAG, "display refresh failed");
    ESP_RETURN_ON_ERROR(send_data_byte(0x00), TAG, "display refresh data failed");
    ESP_RETURN_ON_ERROR(
        wait_busy_active_then_high("display-refresh", REFRESH_BUSY_ACTIVE_TIMEOUT_MS, REFRESH_BUSY_TIMEOUT_MS),
        TAG,
        "refresh busy activity/timeout failed"
    );
    ESP_RETURN_ON_ERROR(send_command(0x02), TAG, "power off failed");
    ESP_RETURN_ON_ERROR(send_data_byte(0x00), TAG, "power off data failed");
    ESP_RETURN_ON_ERROR(wait_busy_high("power-off", INIT_BUSY_TIMEOUT_MS), TAG, "power off busy timeout");
    ESP_LOGI(TAG, "display refresh sequence done");
    return ESP_OK;
}

static esp_err_t sleep_panel(void) {
    if (!EPAPER_USE_RST) {
        ESP_LOGW(TAG, "deep sleep skipped: RST not connected, hardware reset wake is unavailable");
        return ESP_OK;
    }
    ESP_RETURN_ON_ERROR(send_command(0x07), TAG, "sleep command failed");
    ESP_RETURN_ON_ERROR(send_data_byte(0xA5), TAG, "sleep data failed");
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(PIN_RST, 0);
    return ESP_OK;
}

esp_err_t epaper_7in3f_bus_init(void) {
    if (s_bus_ready) {
        return ESP_OK;
    }
    gpio_config_t io = {
        .pin_bit_mask = (1ULL << PIN_DC) | (EPAPER_USE_RST ? (1ULL << PIN_RST) : 0),
        .mode = GPIO_MODE_INPUT_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_RETURN_ON_ERROR(gpio_config(&io), TAG, "gpio output config failed");
    if (EPAPER_USE_RST) {
        ESP_RETURN_ON_ERROR(self_test_output_pin("RST", PIN_RST), TAG, "rst gpio self-test failed");
    } else {
        ESP_LOGW(TAG, "GPIO self-test skipped name=RST pin=NC");
    }
    ESP_RETURN_ON_ERROR(self_test_output_pin("DC", PIN_DC), TAG, "dc gpio self-test failed");
    gpio_config_t busy = {
        .pin_bit_mask = (1ULL << PIN_BUSY),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_RETURN_ON_ERROR(gpio_config(&busy), TAG, "busy gpio config failed");

    spi_bus_config_t buscfg = {
        .mosi_io_num = PIN_MOSI,
        .miso_io_num = -1,
        .sclk_io_num = PIN_SCK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = 4096,
    };
    spi_device_interface_config_t devcfg = {
        .clock_speed_hz = SPI_CLOCK_HZ,
        .mode = 0,
        .spics_io_num = PIN_CS,
        .queue_size = 1,
    };
    ESP_RETURN_ON_ERROR(spi_bus_initialize(SPI2_HOST, &buscfg, SPI_DMA_CH_AUTO), TAG, "spi bus init failed");
    ESP_RETURN_ON_ERROR(spi_bus_add_device(SPI2_HOST, &devcfg, &s_spi), TAG, "spi add device failed");
    s_bus_ready = true;
    ESP_LOGI(TAG, "SPI ready MOSI=%d SCK=%d CS=%d DC=%d RST=%d BUSY=%d clock=%d",
             PIN_MOSI, PIN_SCK, PIN_CS, PIN_DC, PIN_RST, PIN_BUSY, SPI_CLOCK_HZ);
    ESP_LOGI(TAG, "SPI mode=0 write-only MISO disabled, 4-line panel wiring uses MOSI/SCK/CS/DC/RST/BUSY control_bytewise=%d",
             SPI_CONTROL_BYTEWISE_DEBUG);
    log_pin_levels("after bus init");
    return ESP_OK;
}

esp_err_t epaper_7in3f_display_file(const char *path) {
    ESP_LOGI(TAG, "display file start path=%s", path);
    FILE *file = fopen(path, "rb");
    if (!file) {
        ESP_LOGE(TAG, "frame file open failed path=%s", path);
        return ESP_ERR_NOT_FOUND;
    }
    esp_err_t err = init_panel();
    if (err != ESP_OK) {
        fclose(file);
        return err;
    }
    err = send_command(0x10);
    uint8_t chunk[2048];
    size_t total = 0;
    while (err == ESP_OK) {
        size_t n = fread(chunk, 1, sizeof(chunk), file);
        if (n > 0) {
            err = send_bytes(chunk, n, true);
            total += n;
        }
        if (n < sizeof(chunk)) {
            break;
        }
    }
    fclose(file);
    if (err != ESP_OK) {
        return err;
    }
    if (total != EPAPER_7IN3F_FRAME_BYTES) {
        ESP_LOGE(TAG, "frame file size mismatch total=%u expected=%u",
                 (unsigned)total, (unsigned)EPAPER_7IN3F_FRAME_BYTES);
        return ESP_ERR_INVALID_SIZE;
    }
    ESP_LOGI(TAG, "frame bytes sent total=%u", (unsigned)total);
    ESP_RETURN_ON_ERROR(turn_on_display(), TAG, "turn on display failed");
    ESP_LOGI(TAG, "display file done");
    return sleep_panel();
}

esp_err_t epaper_7in3f_clear(uint8_t color) {
    ESP_LOGI(TAG, "clear start color=0x%x", color);
    ESP_RETURN_ON_ERROR(init_panel(), TAG, "init panel failed");
    ESP_RETURN_ON_ERROR(send_command(0x10), TAG, "data command failed");
    uint8_t fill[2048];
    memset(fill, (color << 4) | color, sizeof(fill));
    size_t remaining = EPAPER_7IN3F_FRAME_BYTES;
    while (remaining > 0) {
        size_t n = remaining > sizeof(fill) ? sizeof(fill) : remaining;
        ESP_RETURN_ON_ERROR(send_bytes(fill, n, true), TAG, "clear send failed");
        remaining -= n;
    }
    ESP_RETURN_ON_ERROR(turn_on_display(), TAG, "turn on display failed");
    ESP_LOGI(TAG, "clear done");
    return sleep_panel();
}

static const uint8_t *glyph_for(char c) {
    static const uint8_t blank[7] = {0,0,0,0,0,0,0};
    static const uint8_t glyphs[][7] = {
        {0x0e,0x11,0x13,0x15,0x19,0x11,0x0e}, {0x04,0x0c,0x04,0x04,0x04,0x04,0x0e},
        {0x0e,0x11,0x01,0x02,0x04,0x08,0x1f}, {0x1e,0x01,0x01,0x0e,0x01,0x01,0x1e},
        {0x02,0x06,0x0a,0x12,0x1f,0x02,0x02}, {0x1f,0x10,0x1e,0x01,0x01,0x11,0x0e},
        {0x06,0x08,0x10,0x1e,0x11,0x11,0x0e}, {0x1f,0x01,0x02,0x04,0x08,0x08,0x08},
        {0x0e,0x11,0x11,0x0e,0x11,0x11,0x0e}, {0x0e,0x11,0x11,0x0f,0x01,0x02,0x0c},
        {0x0e,0x11,0x11,0x1f,0x11,0x11,0x11}, {0x1e,0x11,0x11,0x1e,0x11,0x11,0x1e},
        {0x0e,0x11,0x10,0x10,0x10,0x11,0x0e}, {0x1e,0x11,0x11,0x11,0x11,0x11,0x1e},
        {0x1f,0x10,0x10,0x1e,0x10,0x10,0x1f}, {0x1f,0x10,0x10,0x1e,0x10,0x10,0x10},
    };
    static const uint8_t i_glyph[7] = {0x0e,0x04,0x04,0x04,0x04,0x04,0x0e};
    static const uint8_t d_glyph[7] = {0x1e,0x11,0x11,0x11,0x11,0x11,0x1e};
    c = (char)toupper((unsigned char)c);
    if (c >= '0' && c <= '9') return glyphs[c - '0'];
    if (c >= 'A' && c <= 'F') return glyphs[10 + c - 'A'];
    if (c == 'I') return i_glyph;
    if (c == 'D') return d_glyph;
    return blank;
}

static bool text_pixel(const char *text, int x, int y) {
    const int scale = 4;
    const int glyph_w = 5 * scale;
    const int glyph_h = 7 * scale;
    const int spacing = scale;
    int len = strlen(text);
    int total_w = len * glyph_w + (len - 1) * spacing;
    int origin_x = (EPAPER_7IN3F_WIDTH - total_w) / 2;
    int origin_y = (EPAPER_7IN3F_HEIGHT - glyph_h) / 2;
    if (x < origin_x || y < origin_y || y >= origin_y + glyph_h || x >= origin_x + total_w) {
        return false;
    }
    int local_x = x - origin_x;
    int char_cell = glyph_w + spacing;
    int char_index = local_x / char_cell;
    int within = local_x % char_cell;
    if (char_index >= len || within >= glyph_w) {
        return false;
    }
    const uint8_t *glyph = glyph_for(text[char_index]);
    int gx = within / scale;
    int gy = (y - origin_y) / scale;
    return (glyph[gy] & (1 << (4 - gx))) != 0;
}

static uint8_t pattern_color_for(const char *text, int x, int y) {
    const uint8_t bands[7] = {
        EPAPER_7IN3F_BLACK, EPAPER_7IN3F_WHITE, EPAPER_7IN3F_GREEN, EPAPER_7IN3F_BLUE,
        EPAPER_7IN3F_RED, EPAPER_7IN3F_YELLOW, EPAPER_7IN3F_ORANGE,
    };
    uint8_t color = bands[(x * 7) / EPAPER_7IN3F_WIDTH];
    if (x < 4 || y < 4 || x >= EPAPER_7IN3F_WIDTH - 4 || y >= EPAPER_7IN3F_HEIGHT - 4) {
        color = EPAPER_7IN3F_BLACK;
    }
    if ((x < 48 && y < 48) || (x >= EPAPER_7IN3F_WIDTH - 48 && y < 48) ||
        (x < 48 && y >= EPAPER_7IN3F_HEIGHT - 48) || (x >= EPAPER_7IN3F_WIDTH - 48 && y >= EPAPER_7IN3F_HEIGHT - 48)) {
        color = ((x / 8 + y / 8) % 2) ? EPAPER_7IN3F_BLACK : EPAPER_7IN3F_WHITE;
    }
    if (text_pixel(text, x, y)) {
        color = EPAPER_7IN3F_BLACK;
    }
    return color;
}

esp_err_t epaper_7in3f_test_pattern(const char *label) {
    char text[10] = "ID";
    if (label && strlen(label) >= 6) {
        snprintf(text, sizeof(text), "ID%s", label + strlen(label) - 6);
    }
    ESP_LOGI(TAG, "test pattern start label=%s text=%s", label ? label : "", text);
    ESP_RETURN_ON_ERROR(init_panel(), TAG, "init panel failed");
    ESP_RETURN_ON_ERROR(send_command(0x10), TAG, "data command failed");
    uint8_t row[EPAPER_7IN3F_WIDTH / 2];
    for (int y = 0; y < EPAPER_7IN3F_HEIGHT; ++y) {
        for (int x = 0; x < EPAPER_7IN3F_WIDTH; x += 2) {
            uint8_t left = pattern_color_for(text, x, y);
            uint8_t right = pattern_color_for(text, x + 1, y);
            row[x / 2] = (left << 4) | right;
        }
        ESP_RETURN_ON_ERROR(send_bytes(row, sizeof(row), true), TAG, "pattern send failed");
    }
    ESP_RETURN_ON_ERROR(turn_on_display(), TAG, "turn on display failed");
    ESP_LOGI(TAG, "test pattern done");
    return sleep_panel();
}
