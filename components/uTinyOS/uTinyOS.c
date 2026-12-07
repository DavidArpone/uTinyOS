#include "uTinyOS.h"

#include "freertos/idf_additions.h"
#include "freertos/projdefs.h"
#include "portmacro.h"

#include "uEvents.h"
#include "uTaskManager.h"
#include "uModuleManager.h"
#include "uSpiffs.h"
#include "esp_log.h"
#include "esp_system.h"
#include <stdlib.h>
#include <string.h>

static void uTinyOS(void * pvParameters);
static void handler_uWIFI(void * pvParameters);
static void handler_uHTTP(void * pvParameters);
static void handler_uOTA(void * pvParameters);



void start_uTinyOS(){

	ESP_LOGI("START", "1 - Antes de uTask_init");
	uTask_init();

	ESP_LOGI("START", "2 - Antes de SPIFFS");
	uSpiffs_mount();

	FILE *f = fopen("/spiffs/setWifi.html", "r");

	if(f == NULL){
	    ESP_LOGI("SPIFFS", "No se pudo abrir setWifi.html");
	} else {
	    ESP_LOGI("SPIFFS", "setWifi.html encontrado");
	    fclose(f);
	}

	ESP_LOGI("START", "3 - Antes de crear cola");
	uM2uT = xQueueCreate(50, sizeof(genericQueueStruct));

	uTaskConfig_t uTinyTask = { "uTinyOS",
		 uTINYOS,
	 	uTinyOS,
		 NULL,
		 NULL,
		 4069,
		 24,
		 1,
		 NULL
	};


	ESP_LOGI("START", "4 - Antes de crear uTinyOS");
	uTask_create(uTinyTask);

	ESP_LOGI("START", "5 - Antes de ModuleManagerStartUp");
	uModuleManagerStartUp();

	ESP_LOGI("START", "6 - ModuleManagerStartUp finalizado");

}


void uTinyOS(void *pvParameters){

	genericQueueStruct argument;

	genericQueueStruct *argumentTask = malloc(sizeof(genericQueueStruct));

	while(true){

		xQueueReceive(uM2uT, &argument, portMAX_DELAY);

		*argumentTask = argument;

		switch (argument.sender) {

			case uHTTPSERVER:
			     handler_uHTTP(&argument);
				break;

			case uWIFI:

				uTaskConfig_t wifi = {

					"handler_uWIFI",
					uTINYOS,
					handler_uWIFI,
					NULL,
					argumentTask,
					2048,
					23,
					1,
					NULL,

				};

				uTask_create(wifi);

				break;
			case uOTA:
			    handler_uOTA(&argument);
			    break;

			default:
				free(argumentTask);
				break;

		}


	}


}

void handler_uHTTP(void * pvParameters){

	genericQueueStruct *argument =  pvParameters;

	switch (argument->event) {

		case uHTTP_POSTCRED:

			credentials c = argument->config.wifiCred;

			genericQueueStruct msg = {

				.event = uWifi_CONNECT,
				.config.wifiCred = c

			};

			ESP_LOGI("RECIBIDO", "%s",c.ssid);
			ESP_LOGI("RECIBIDO", "%s",c.psw);

			xQueueSend(*(uModulesArray[uWIFI_VECT].module.uTOSQueue), &msg, 0);

			break;
	    case uOTA_BEGIN:
		case uOTA_CHUNK:
		case uOTA_END:
                    argument->sender = uTINYOS;
                    argument->reciver = uOTA;
                    xQueueSend(*(uModulesArray[uOTA_VECT].module.uTOSQueue), argument, portMAX_DELAY);
		    break;
		default:
			break;

	}
}
void handler_uOTA(void * pvParameters){

	genericQueueStruct *argument =  pvParameters;

	switch (argument->event) {

	    case uOTA_START:
				ESP_LOGI("uOTA", "Modulo OTA iniciado correctamente");
				break;
		case uOTA_DONE:
			    ESP_LOGI("uOTA", "El codigo se cargo correntamente en flash, reiniciando...");
				vTaskDelay(pdMS_TO_TICKS(500));
				esp_restart();
				break;
		case uOTA_FAIL:
		        ESP_LOGE("uOTA", "Ocurrio un error durante la actualizacion OTA"); //next updates is add control errors
				break;
		default:
			    break;

	}
}

void handler_uWIFI(void * pvParameters){

	genericQueueStruct *argument =  pvParameters;

	switch (argument->event) {

		case uWifi_SUCCESCREDENTIALS: {

			credentials c = argument->config.wifiCred;

			genericDriverNVS blop = {

				.event = uNVS_SAVE,
				.label = "WiFi_Cred",
				.saveCell.key = "Cred",
				.saveCell.body.credentials = c

			};

			uTaskConfig_t module = uModulesArray[uNVS_VECT].module;

			module.owner = uTINYOS;
			module.parameters = &blop;

			uTask_create(module);

			break;

		}

		case uWifi_START: {

			genericDriverNVS blop = {

				.event = uNVS_READ,
				.taskHandler = xTaskGetCurrentTaskHandle(),
				.label = "WiFi_Cred",
				.saveCell.key = "Cred"

			};

			uTaskConfig_t module = uModulesArray[uNVS_VECT].module;

			module.owner = uTINYOS;
			module.parameters = &blop;

			uTask_create(module);

			ulTaskNotifyTake(pdTRUE, portMAX_DELAY);


			if(blop.event == uNVS_SUCCESS && blop.saveCell.body.credentials.ssid[0] != '\0'){

				ESP_LOGI("START", "Leyendo CRED");

				credentials c = blop.saveCell.body.credentials;

				genericQueueStruct wifiConnect = {

					.event = uWifi_CONNECT,
					.sender = uTINYOS,
					.reciver = uWIFI,
					.config.wifiCred = c

				};

				xQueueSend(*(uModulesArray[uWIFI_VECT].module.uTOSQueue), &wifiConnect, 0);

			}else{

				ESP_LOGI("START", "Creando AP");

				genericQueueStruct wifiAP = {

					.event = uWifi_AP,
					.sender = uTINYOS,
					.reciver = uWIFI

				};

				xQueueSend(*(uModulesArray[uWIFI_VECT].module.uTOSQueue), &wifiAP, 0);


			}


			break;
		}

		default:
			break;

	}

	vTaskDelete(NULL);

}
