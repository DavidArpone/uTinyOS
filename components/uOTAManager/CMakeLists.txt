idf_component_register(
		SRCS "uOTAManager.c"

        INCLUDE_DIRS
        	"include"

        REQUIRES
            uTaskManager
            app_update
            uEvents
            log
)
