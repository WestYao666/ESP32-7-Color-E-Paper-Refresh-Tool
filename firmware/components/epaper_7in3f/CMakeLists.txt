idf_component_register(
    SRCS "epaper_7in3f.c"
    INCLUDE_DIRS "include"
    REQUIRES driver esp_timer board_config
)
