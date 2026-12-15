#include <stdio.h>
#include <stdlib.h>
#include "uOTAManager.h"
#include "uTaskManager.h"
#include "esp_ota_ops.h"
#include "esp_log.h"

QueueHandle_t uT2uOM;
static void task_ota_manager(void *pvParameters);
static TaskHandle_t uOTAHandler = NULL;

void uOTA_init(void *pvParameters) {

    uT2uOM = xQueueCreate(10, sizeof(genericQueueStruct));

    uTaskConfig_t task_event = {
        "OTA Driver",
        uOTA,
        task_ota_manager,
        &uOTAHandler,
        NULL,
        8192,
        23,
        0,
        NULL
    };
    uTask_create(task_event);

    genericQueueStruct msg = {
        .event = uOTA_START,
        .sender = uOTA,
        .reciver = uTINYOS,
        .config.trash = true
    };

    xQueueSend(uM2uT, &msg, 0);
    vTaskDelete(NULL);
}

static void task_ota_manager(void *pvParameters) {

    genericQueueStruct msg;
    esp_err_t err;
    esp_ota_handle_t ota_handle = 0;
    const esp_partition_t *update_partition = NULL;

    while (1) {

        xQueueReceive(uT2uOM, &msg, portMAX_DELAY);

        switch (msg.event) {

            case uOTA_BEGIN:
                update_partition = esp_ota_get_next_update_partition(NULL); //devuelve la siguiente particion de la aplicacion ota para escribirla
                if (update_partition != NULL) {
                    err = esp_ota_begin(update_partition, OTA_SIZE_UNKNOWN, &ota_handle); //;a particion se borra hasta alcanzar el tamanio, si no se conoce se borra toda la particion. asigna memoria que permanece  en uso hasta llamar a ota_end
                    if (err == ESP_OK) {
                        ESP_LOGI("uOTA", "Espacio reservado correctamente");
                    } else {
                        ESP_LOGE("uOTA", "Ocurrio un error al reservar espacio");
                        genericQueueStruct out_msg = {
                            .sender = uOTA,
                            .reciver = uTINYOS,
                            .event = uOTA_FAIL,
                            .config.trash = true
                        };
                        xQueueSend(uM2uT, &out_msg, 0);
                    }
                }
                break;

            case uOTA_CHUNK:

                err = esp_ota_write(ota_handle, msg.config.ota.data, msg.config.ota.size);
                free(msg.config.ota.data);
                if (err == ESP_OK) {
                    ESP_LOGI("uOTA", "Bloque escrito correctamente");
                } else {
                    ESP_LOGE("uOTA", "No se pudo escribir el bloque (%u bytes): %s",
                                         (unsigned)msg.config.ota.size, esp_err_to_name(err));
                    genericQueueStruct out_msg = {
                        .sender = uOTA,
                        .reciver = uTINYOS,
                        .event = uOTA_FAIL,
                        .config.trash = true
                    };
                    xQueueSend(uM2uT, &out_msg, 0);
                }
                break;

            case uOTA_END:

                err = esp_ota_end(ota_handle); //finaliza la actualizacion ota y valida la imagen de aplicacion recien escrita
                if (err == ESP_OK) {
                    err = esp_ota_set_boot_partition(update_partition); //coloca como aplicacion a iniciar a esta nueva que se flasheo.
                    if (err == ESP_OK) {
                        ESP_LOGI("uOTA", "Finalizo correctamente OTA");
                        genericQueueStruct out_msg = {
                            .sender = uOTA,
                            .reciver = uTINYOS,
                            .event = uOTA_DONE,
                            .config.trash = true
                        };
                        xQueueSend(uM2uT, &out_msg, 0);
                    }
                } else {
                    ESP_LOGE("uOTA", "Ocurrio un error al finalizar OTA");
                    genericQueueStruct out_msg = {
                        .sender = uOTA,
                        .reciver = uTINYOS,
                        .event = uOTA_FAIL,
                        .config.trash = true
                    };
                    xQueueSend(uM2uT, &out_msg, 0);
                }
                break;

            default:
                break;
        }
    }
}
