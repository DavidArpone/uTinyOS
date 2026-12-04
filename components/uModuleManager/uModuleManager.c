#include "uModuleManager.h"

#include "freertos/idf_additions.h"
#include <stdio.h>
#include <string.h>
#include "esp_log.h"

#include "uEvents.h"
#include "uWifiManager.h"
#include "uHTTPServer.h"
#include "uTaskManager.h"
#include "uDriverNVS.h"

/*
typedef struct{
	
	const char name[32];
	const char owner[16];
	TaskFunction_t entry;
	TaskHandle_t *handle;
	void *parameters;
	uint32_t stackSize;
	UBaseType_t priority;
	UBaseType_t coreID;
	S
	genericQueueStruct *uTOSQueue;
	
} uTaskConfig_t;
*/

#define uWIFI_STARTUP	true
#define uHTTP_STARTUP	true
#define uNVS_STARTUP	true

genericDriverNVS blopNVS = {
	.event = uNVS_START,
};

TaskHandle_t handlers[25] = {
	NULL
};

uModuleItem uModulesArray[] = {
	
	{ { 
		"uDriverNVS",
		uDriverNVS,
		task_uDriverNVS,
		&handlers[uNVS_VECT],
		&blopNVS,
		2048,
		24,
		tskNO_AFFINITY,
		NULL
	},
	uNVS_STARTUP
 	},
	{ {
		 "uWifi", 
		 uWIFI, 
		 uWifi_init, 
		 &handlers[uWIFI_VECT], 
		 NULL, 
		 4096, 
		 24, 
		 0, 
		 &uT2uWM 
	}, 
	uWIFI_STARTUP
 	}, 
	{ { 
		"uHTTPServer",
		uHTTPSERVER,
		start_webserver,
		&handlers[uHTTP_VECT],
		NULL,
		2048,
		24,
		tskNO_AFFINITY,
		NULL
	},
	uHTTP_STARTUP
 	}
	
};


void uModuleManagerStartUp(){
	
	for(int i = 0; i < MODULES; i++){
		
		if(uModulesArray[i].initOnStart == true){
			
			ESP_LOGI("uMODULE", "LEVANTANDO MODULO: %s", uModulesArray[i].module.name);
			
			uTask_create(uModulesArray[i].module);
			
			
		}
		
	}
	
}

