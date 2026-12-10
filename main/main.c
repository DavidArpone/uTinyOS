#include "app.h"
#include "freertos/idf_additions.h"
#include "uTinyOS.h"

#include "driver/gpio.h"
#include "uWifiManager.h"

#include "esp_log.h"
#include "esp_cpu.h"
#include "esp_timer.h"

#include <stdio.h>
#include <stdbool.h>
#include <unistd.h>

#define GREEN 0
#define RED 46
#define BLUE 45

void app_main(void){
	
	bool first = true;
		
	gpio_set_direction(GREEN, GPIO_MODE_OUTPUT);
	gpio_set_direction(RED, GPIO_MODE_OUTPUT);
	gpio_set_direction(BLUE, GPIO_MODE_OUTPUT);
	
	gpio_set_level(GREEN, 1);
	gpio_set_level(RED, 0);
	gpio_set_level(BLUE, 1);
	
	start_uTinyOS();
	
	int64_t inicio = esp_timer_get_time();
	uint32_t ciclos_inicio = esp_cpu_get_cycle_count();
	uint32_t ciclos_fin, ciclos;
	int64_t fin;
	
	gpio_set_level(RED, 1);
	
    while (true) {
        
		if(wifi_status_flag == WIFI_CONNECT){
			
			if(first){
				fin = esp_timer_get_time();
				ciclos_fin = esp_cpu_get_cycle_count();
				first = false;
				ciclos = ciclos_fin - ciclos_inicio;

				ESP_LOGI("BENCH", "Ciclos CPU: %lu", (unsigned long)ciclos);
				ESP_LOGI("BENCH", "Tiempo: %lld us", (long long)(fin - inicio));
			}
			
			
			gpio_set_level(GREEN, 1);
			gpio_set_level(BLUE, 0);
			gpio_set_level(RED, 1);
			
			
		
		}else{
		
			gpio_set_level(RED, 1);
			vTaskDelay(100/portTICK_PERIOD_MS);
			
			gpio_set_level(RED,0);
			vTaskDelay(100/portTICK_PERIOD_MS);
			
		}
		
		vTaskDelay(1000/portTICK_PERIOD_MS);
		
		
    }
}
