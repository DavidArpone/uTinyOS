#ifndef UDRIVER_H

#define UDRIVER_H
#include <stdint.h>
/*Enumerativos que definin los atributos del pin*/
typedef enum {
    uBAJO,
    uALTO
}uGPIO_estado;
typedef enum {
    ENTRADA,
    SALIDA
}uGPIO_sentido;

typedef enum {
    SIN,
    PULLUP,
    PULLDOWN
}uGPIO_res;

typedef enum {
    SIN,
    FLANCO_SUBIDA,
    FLANCO_BAJADA,
    FLANCO_AMBOS
}uGPIO_interr;

/*Estructura que representa al pin*/
typedef struct {
    uint8_t num;
    uGPIO_sentido sentido;
    uGPIO_res res;
    uGPIO_interr interr;
}uGPIO;

void GPIO_init (const uGPIO* config);
void GPIO_write(uint8_t pin,uGPIO_estado estado);
uGPIO_estado GPIO_read(uint8_t pin);
void GPIO_toggle(uint8_t pin);

#endif
