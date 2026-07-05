#include "status.h"

#include <stdio.h>
#include <string.h>

#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

static SemaphoreHandle_t s_lock;
static epaper_status_t s_status;
static uint32_t s_job_seq;

void epaper_status_init(void) {
    s_lock = xSemaphoreCreateMutex();
    memset(&s_status, 0, sizeof(s_status));
    s_status.state = EPAPER_STATE_IDLE;
}

const char *epaper_status_state_name(epaper_state_t state) {
    switch (state) {
    case EPAPER_STATE_IDLE: return "idle";
    case EPAPER_STATE_UPLOADING: return "uploading";
    case EPAPER_STATE_QUEUED: return "queued";
    case EPAPER_STATE_REFRESHING: return "refreshing";
    case EPAPER_STATE_DONE: return "done";
    case EPAPER_STATE_ERROR: return "error";
    default: return "error";
    }
}

bool epaper_status_is_busy(void) {
    bool busy;
    xSemaphoreTake(s_lock, portMAX_DELAY);
    busy = s_status.state == EPAPER_STATE_UPLOADING || s_status.state == EPAPER_STATE_QUEUED || s_status.state == EPAPER_STATE_REFRESHING;
    xSemaphoreGive(s_lock);
    return busy;
}

void epaper_status_begin_job(epaper_state_t state, char *job_id_out, size_t job_id_out_size) {
    xSemaphoreTake(s_lock, portMAX_DELAY);
    int64_t now_ms = esp_timer_get_time() / 1000;
    snprintf(s_status.job_id, sizeof(s_status.job_id), "%lld-%03lu", (long long)now_ms, (unsigned long)(++s_job_seq));
    s_status.state = state;
    s_status.progress = 0;
    s_status.error_code[0] = '\0';
    s_status.error_message[0] = '\0';
    if (job_id_out && job_id_out_size > 0) {
        strlcpy(job_id_out, s_status.job_id, job_id_out_size);
    }
    xSemaphoreGive(s_lock);
}

void epaper_status_set_state(epaper_state_t state, int progress) {
    xSemaphoreTake(s_lock, portMAX_DELAY);
    s_status.state = state;
    s_status.progress = progress;
    xSemaphoreGive(s_lock);
}

void epaper_status_set_done(void) {
    xSemaphoreTake(s_lock, portMAX_DELAY);
    s_status.state = EPAPER_STATE_DONE;
    s_status.progress = 100;
    s_status.error_code[0] = '\0';
    s_status.error_message[0] = '\0';
    xSemaphoreGive(s_lock);
}

void epaper_status_set_error(const char *code, const char *message) {
    xSemaphoreTake(s_lock, portMAX_DELAY);
    s_status.state = EPAPER_STATE_ERROR;
    s_status.progress = 0;
    strlcpy(s_status.error_code, code ? code : "internal_error", sizeof(s_status.error_code));
    strlcpy(s_status.error_message, message ? message : "", sizeof(s_status.error_message));
    xSemaphoreGive(s_lock);
}

void epaper_status_snapshot(epaper_status_t *out) {
    xSemaphoreTake(s_lock, portMAX_DELAY);
    *out = s_status;
    xSemaphoreGive(s_lock);
}

