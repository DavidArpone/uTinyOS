#pragma once

#include "freertos/idf_additions.h"
#include "uEvents.h"


void uOTA_init(void *pvParameters);
extern QueueHandle_t uT2uOM; //OTA MANAGER
