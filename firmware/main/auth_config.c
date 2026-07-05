#include "auth_config.h"

#include <string.h>

#include "secrets_defaults.h"

bool auth_config_token_matches(const char *token) {
    return token != NULL && strcmp(token, EPAPER_AUTH_TOKEN) == 0;
}

const char *auth_config_token(void) {
    return EPAPER_AUTH_TOKEN;
}

