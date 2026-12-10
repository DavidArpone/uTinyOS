#include "uHTTPServer.h"
#include "esp_err.h"
#include "esp_http_server.h"
#include "freertos/idf_additions.h"
#include "portmacro.h"
#include "uEvents.h"
#include <stdio.h>

static const char file_index[] 			= "/uTinyOS_UI/index.html";
static const char file_home[] 			= "/uTinyOS_UI/pages/home.html";
static const char file_modulesmanager[] = "/uTinyOS_UI/pages/modulesmanager.html";
static const char file_nvs[] 			= "/uTinyOS_UI/pages/nvs.html";
static const char file_OTA[] 			= "/uTinyOS_UI/pages/OTA.html";
static const char file_utinyos[] 		= "/uTinyOS_UI/pages/utinyos.html";
static const char file_wifimanager[] 	= "/uTinyOS_UI/pages/wifimanager.html";
static const char file_styles[] 			= "/uTinyOS_UI/styles/styles.css";
static const char file_actions[] 			= "/uTinyOS_UI/actions/actions.js";

static esp_err_t wifimanager_post_handler(httpd_req_t *);
static esp_err_t ota_post_handler(httpd_req_t *);
static esp_err_t static_file_handler(httpd_req_t *);
static esp_err_t sendFile(httpd_req_t * req, char * file, char * type);

static httpd_handle_t server;

static const httpd_uri_t url_index_get = {
	
			.uri = "/",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_index
	
};

static const httpd_uri_t url_actions_get = {
	
			.uri = "/actions/actions.js",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_actions
	
};

static const httpd_uri_t url_wifimanager_get = {

			.uri = "/pages/wifimanager.html",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_wifimanager

};

static const httpd_uri_t url_styles_get = {

			.uri = "/styles/styles.css",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_styles

};

static const httpd_uri_t url_wifimanager_post = {

			.uri = "/",
			.method = HTTP_POST,
			.handler = wifimanager_post_handler,
			.user_ctx = NULL

};

static const httpd_uri_t url_ota_get = {

			.uri = "/pages/OTA.html",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_OTA

};
static const httpd_uri_t url_ota_post = {

			.uri = "/pages/OTA.html",
			.method = HTTP_POST,
			.handler = ota_post_handler,
			.user_ctx = NULL

};

static const httpd_uri_t url_home_get = {
		
			.uri = "/pages/home.html",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_home
	
};

static const httpd_uri_t url_modulesmanager_get = {
	
			.uri = "/pages/modulesmanager.html",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_modulesmanager
};

static const httpd_uri_t url_nvs_get = {
	
			.uri = "/pages/nvs.html",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_nvs
	
};

static const httpd_uri_t url_utinyos_get = {
	
			.uri ="/pages/utinyos.html",
			.method = HTTP_GET,
			.handler = static_file_handler,
			.user_ctx = (void *)file_utinyos		
};


void start_webserver(void * pvParameters){

	uWS2uT = xQueueCreate(10, sizeof(genericQueueStruct));

	httpd_config_t config = HTTPD_DEFAULT_CONFIG();
	
	config.max_uri_handlers = 24;

	server = NULL;

	if(httpd_start(&server, &config) == ESP_OK){

		//Server mount
		
		if(httpd_register_uri_handler(server, &url_index_get) == ESP_OK){

					//URL handler get is ok

		}

		if(httpd_register_uri_handler(server, &url_actions_get) == ESP_OK){

			//URL handler get is ok

		}

		if(httpd_register_uri_handler(server, &url_home_get) == ESP_OK){

			//URL handler get is ok

		}

		if(httpd_register_uri_handler(server, &url_modulesmanager_get) == ESP_OK){

			//URL hanlder post is ok

		}
		if(httpd_register_uri_handler(server, &url_nvs_get) == ESP_OK){

			//URL handler get is ok

		}
		if(httpd_register_uri_handler(server, &url_ota_get) == ESP_OK){

			//URL hanlder post is ok

		}
		
		if(httpd_register_uri_handler(server, &url_ota_post) == ESP_OK){

					//URL hanlder post is ok

		}
		
		if(httpd_register_uri_handler(server, &url_styles_get) == ESP_OK){

					//URL hanlder post is ok

		}
		
		if(httpd_register_uri_handler(server, &url_utinyos_get) == ESP_OK){

					//URL hanlder post is ok

		}
		
		if(httpd_register_uri_handler(server, &url_wifimanager_get) == ESP_OK){

					//URL hanlder post is ok

		}
		if(httpd_register_uri_handler(server, &url_wifimanager_post) == ESP_OK){

							//URL hanlder post is ok

		}
		

	}

	vTaskDelete(NULL);

}


static esp_err_t sendFile(httpd_req_t *req, char *file, char *type){
	
	FILE *f = fopen(file, "r");


	if(f == NULL){

		//setWifi.html not found
		httpd_resp_send_404(req);
		return ESP_FAIL;

	}

	httpd_resp_set_type(req, type);

	char buffer[128];

	while(fgets(buffer, sizeof(buffer), f)){

		httpd_resp_send_chunk(req, buffer, strlen(buffer));

	}

	fclose(f);

	httpd_resp_send_chunk(req, NULL, 0);

	return ESP_OK;
	
}


esp_err_t wifimanager_post_handler(httpd_req_t *req){

    char *buffer = malloc(req->content_len + 1);

    if(buffer == NULL){
        httpd_resp_send_500(req);
        return ESP_FAIL;
    }

    int received = 0;

    while(received < req->content_len){

        int ret = httpd_req_recv(
            req,
            buffer + received,
            req->content_len - received
        );

        if(ret <= 0){
            free(buffer);
            httpd_resp_send_500(req);
            return ESP_FAIL;
        }

        received += ret;
    }

    buffer[received] = '\0';

    char ssid[32] = {0};
    char psw[64] = {0};

    if(httpd_query_key_value(buffer, "ssid", ssid, sizeof(ssid)) != ESP_OK ||
       httpd_query_key_value(buffer, "psw", psw, sizeof(psw)) != ESP_OK){

        free(buffer);
        httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Invalid credentials");
        return ESP_FAIL;
    }

    credentials c = {0};

    strlcpy(c.ssid, ssid, sizeof(c.ssid));
    strlcpy(c.psw, psw, sizeof(c.psw));

    genericQueueStruct msg = {
        .event = uHTTP_POSTCRED,
        .sender = uHTTPSERVER,
        .reciver = uTINYOS,
        .config.wifiCred = c
    };

    BaseType_t sent = xQueueSend(uM2uT, &msg, 0);

    free(buffer);

    if(sent != pdPASS){
        httpd_resp_send_500(req);
        return ESP_FAIL;
    }

    httpd_resp_sendstr(req, "Credentials received");

    return ESP_OK;
}

esp_err_t ota_post_handler(httpd_req_t *req){

    if (req->content_len <= 0) {  //verify that the archive is not void
        httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Empty file");
        return ESP_FAIL;
    }

    genericQueueStruct msg_init = {
        .event = uOTA_BEGIN,
        .sender = uHTTPSERVER,
        .reciver = uTINYOS,
        .config.trash = true
    };

    xQueueSend(uM2uT, &msg_init, portMAX_DELAY);

    int received = 0;

    while(received < req->content_len){

        char *buffer = malloc(2048); //ya que uOTA libera a medida que usa

        if (buffer == NULL){

            httpd_resp_send_500(req);
            return ESP_FAIL;

        }


        int ret = httpd_req_recv( //lee lo que entre en el buffer de la solicitud
            req,
            buffer,
            2048
        );


        if(ret <= 0){

            free(buffer);
            httpd_resp_send_500(req);
            return ESP_FAIL;

        } else {

             genericQueueStruct   msg_out = {
                .event = uOTA_CHUNK,
                .sender = uHTTPSERVER,
                .reciver = uTINYOS,
                .config.ota.data = (uint8_t *) buffer,
                .config.ota.size = ret
             };
            xQueueSend(uM2uT, &msg_out, portMAX_DELAY); // portMAX_DELAY --> wait for the queue is free
        }
        received += ret;
    };

    genericQueueStruct msg_end = {
        .event = uOTA_END,
        .sender = uHTTPSERVER,
        .reciver = uTINYOS,
        .config.trash = true
    };

    xQueueSend(uM2uT, &msg_end,portMAX_DELAY );
    httpd_resp_sendstr(req, "OTA OK");
    return ESP_OK;
}


static esp_err_t static_file_handler(httpd_req_t *req){
	
	//Universal get file handler
	
    const char *file = (const char *)req->user_ctx;

    const char *type = "text/plain";

    if (strstr(file, ".html"))
        type = "text/html";
    else if (strstr(file, ".css"))
        type = "text/css";
    else if (strstr(file, ".js"))
        type = "application/javascript";

    return sendFile(req, (char *)file, (char *)type);
}