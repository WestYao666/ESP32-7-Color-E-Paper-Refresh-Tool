#pragma once

#include <stdbool.h>

bool auth_config_token_matches(const char *token);
const char *auth_config_token(void);

