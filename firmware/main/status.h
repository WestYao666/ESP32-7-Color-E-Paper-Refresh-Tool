#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

typedef enum {
    EPAPER_STATE_IDLE = 0,
    EPAPER_STATE_UPLOADING,
    EPAPER_STATE_QUEUED,
    EPAPER_STATE_REFRESHING,
    EPAPER_STATE_DONE,
    EPAPER_STATE_ERROR,
} epaper_state_t;

typedef struct {
    epaper_state_t state;
    char job_id[32];
    int progress;
    char error_code[32];
    char error_message[128];
} epaper_status_t;

void epaper_status_init(void);
const char *epaper_status_state_name(epaper_state_t state);
bool epaper_status_is_busy(void);
void epaper_status_begin_job(epaper_state_t state, char *job_id_out, size_t job_id_out_size);
void epaper_status_set_state(epaper_state_t state, int progress);
void epaper_status_set_done(void);
void epaper_status_set_error(const char *code, const char *message);
void epaper_status_snapshot(epaper_status_t *out);
