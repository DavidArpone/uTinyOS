idf_component_register(
		SRCS "uModuleManager.c"

		INCLUDE_DIRS
			"include"

		REQUIRES
			log
			uEvents
			uTaskManager
			uWifiManager
			uHTTPServer
			uTinyOS
			uDriverNVS
			uOTAManager
)
