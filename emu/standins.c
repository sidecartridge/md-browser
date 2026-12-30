/* File: standins.c
 * Description: what the firmware needs, in the EmuMD build, from the files
 * mdfw.ini leaves out. Hardware only: nothing here stands in for the
 * firmware's own logic.
 */
#include <unistd.h>

#include "cardguard.h"
#include "cyw43.h"
#include "usb_mass.h"

/* usb_mass.c and usb_descriptors.c drive the RP2040's USB through TinyUSB.
 * EmuMD has no USB, and its VBUS pin always reads low. A file plugs the cable
 * in, for what the firmware shows then; no computer ever sees the card. */
bool usb_mass_init(void) { return false; }

int emu_gpio_get(cyw43_t *self, int gpio, bool *val) {
  if (gpio != CYW43_WL_GPIO_VBUS_PIN) return cyw43_gpio_get(self, gpio, val);
  *val = access("usb-cable", F_OK) == 0;
  return 0;
}

/* cardguard.c works on the card driver's own functions; EmuMD's card is a
 * folder, and always answers. */
void cardguard_install(void) {}

/* The linker script's end of the heap, which unzip.c compares with sbrk() to
 * report free memory in debug builds. The number means nothing here. */
char __StackLimit;
