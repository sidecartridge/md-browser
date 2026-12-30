/* File: mngr_cable.c
 * Description: the firmware's own mngr.c, whose look at the USB cable goes to
 * standins.c. EmuMD's own function, always "no cable", keeps its name.
 */
#include "cyw43.h"
int emu_gpio_get(cyw43_t *self, int gpio, bool *val);
#define cyw43_gpio_get emu_gpio_get
#include "../rp/src/mngr.c"
