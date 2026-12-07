#include "uDriverGPIO.h"
#include <driver/gpio.h>
/*En este archivo lo que hacemos es traducir las funciones que utiliza el SO con las oficiales de ESP
para poder manipular los pines fisicos, basicamente es un wrapping de gpio.h*/
void GPIO_init(const uGPIO* config){
    // 1. Declarar la estructura nativa de configuración de ESP-IDF
    //Inicializar en cero evita que los campos que no configures explícitamente contengan basura de memoria.
    gpio_config_t io_conf = {0};

    // 2. Máscara de bits para seleccionar el pin exacto
    // (1ULL desplaza un 1 de 64 bits 'config->num' posiciones hacia la izquierda)
    io_conf.pin_bit_mask = (1ULL << config->num);

    // 3. Traducir el sentido (ENTRADA / SALIDA) al modo nativo de ESP-IDF
    switch (config->sentido) {
        case ENTRADA:
            io_conf.mode = GPIO_MODE_INPUT;
            break;
        case SALIDA:
            io_conf.mode = GPIO_MODE_OUTPUT;
            break;
        default:
            io_conf.mode = GPIO_MODE_DISABLE;
            break;
    }
    //4. Traducir el tipo de resistencia del pin
    switch (config->res)
    {
    case SIN:
        io_conf.pull_up_en = GPIO_PULLUP_DISABLE;
        io_conf.pull_down_en = GPIO_PULLDOWN_DISABLE;
        break;
    case PULLUP:
        io_conf.pull_up_en = GPIO_PULLUP_ENABLE;
        io_conf.pull_down_en = GPIO_PULLDOWN_DISABLE;
        break;
    case PULLDOWN:
        io_conf.pull_up_en = GPIO_PULLUP_DISABLE;
        io_conf.pull_down_en = GPIO_PULLDOWN_ENABLE;
        break;
    default:
        break;
    }
    //5. Traducir el modo de interrupcion
        switch (config->interr)
    {
    case SIN:
        io_conf.intr_type = GPIO_INTR_DISABLE;
        break;
    case FLANCO_SUBIDA:
        io_conf.intr_type = GPIO_INTR_POSEDGE;
        break;
    case FLANCO_BAJADA:
        io_conf.intr_type = GPIO_INTR_NEGEDGE;
        break;
    case FLANCO_AMBOS:
        io_conf.intr_type = GPIO_INTR_ANYEDGE;
        break;
        default:
        break;
    }
    gpio_config(&io_conf);
}   
void GPIO_write(uint8_t pin,uGPIO_estado estado){
    if (estado==ALTO){
        gpio_set_level(pin,1);
    }
    else 
        gpio_set_level(pin,0);
}
uGPIO_estado GPIO_read(uint8_t pin){
    if (gpio_get_level(pin)){
        return uALTO;
    }
    else{
        return uBAJO;
    }
}
void GPIO_toggle (uint8_t pin){
    if (GPIO_read(pin)==uALTO){
        GPIO_write(pin,uBAJO);
    }
    else{
        GPIO_write(pin,uALTO);
    }
}